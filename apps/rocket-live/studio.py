"""Non-streaming, loopback-only LM Studio client. No tools, files or MIDI ports."""
import http.client
import json
import os
import re

from rocket import KEYS, MAX_STEP, Blocked, check_patch, validate_deltas

DEFAULT_MODEL = "openai/gpt-oss-20b"
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": list(KEYS),
    "properties": {k: {"type": "integer", "minimum": -MAX_STEP, "maximum": MAX_STEP}
                   for k in KEYS}
}
SYSTEM = """You are a Waldorf Rocket sound editor. Output exactly one JSON object.
Return all six keys cutoff, resonance, env_mod, decay, lfo_speed, lfo_depth.
Values are signed integer OFFSETS, never final positions. Leave unchanged at 0.
Use -12 to +12. Change at most THREE controls per request. Prefer small changes.
Cutoff is filter frequency, resonance is filter emphasis, env_mod is filter envelope
amount, decay is envelope time, LFO speed and depth affect existing modulation.
Assume low-pass mode for brighter/darker if not specified. Lower cutoff for darker.
Filter mode, boost, pitch, LFO destination, tempo and all other settings are outside
your control. Do not assume you can hear anything. For unrelated or unsupported
requests return six zeros. Never emit notes, MIDI bytes, scripts, or explanations."""


def unique_object(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise Blocked("Duplicate JSON keys in response.")
    return obj


def parse_json(raw):
    try:
        return json.loads(raw, object_pairs_hook=unique_object)
    except (TypeError, ValueError, RecursionError) as exc:
        raise Blocked("LM Studio returned invalid JSON. No changes made.") from exc


class Studio:
    def __init__(self, port=None, timeout=90):
        self.port = int(port if port is not None else os.getenv("LM_STUDIO_PORT", "1234"))
        if not 1 <= self.port <= 65535:
            raise Blocked("Set LM_STUDIO_PORT to a valid local port.")
        self.timeout = timeout

    def _request(self, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        headers = {"Content-Type": "application/json"}
        token = os.getenv("LM_STUDIO_API_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            connection.request("POST" if body else "GET", path,
                               json.dumps(body).encode() if body else None, headers)
            response = connection.getresponse()
            if response.status != 200:
                hint = {401: "Check LM_STUDIO_API_TOKEN.", 403: "Check local server access.",
                        400: "Check the model and JSON schema support.",
                        500: "Check the loaded model and LM Studio server log."}
                raise Blocked(f"LM Studio HTTP {response.status}. " +
                              hint.get(response.status, "Check the local server."))
            raw = response.read(512001)
            if len(raw) > 512000:
                raise Blocked("Oversized LM Studio response.")
            return parse_json(raw)
        except (OSError, http.client.HTTPException) as exc:
            raise Blocked(f"LM Studio unavailable on 127.0.0.1:{self.port}. "
                          "Load GPT-OSS 20B and start its local server.") from exc
        finally:
            connection.close()

    def identify(self):
        data = self._request("/v1/models")
        models = data.get("data") if isinstance(data, dict) else None
        if not isinstance(models, list):
            raise Blocked("Invalid model list from LM Studio.")
        ids = {m["id"] for m in models if isinstance(m, dict) and type(m.get("id")) is str
               and re.search(r"(?:^|/)gpt-oss-20b(?:$|[-:@._])", m["id"], re.I)}
        explicit = os.getenv("ROCKET_MODEL_ID")
        if explicit:
            if explicit not in ids:
                raise Blocked("Requested GPT-OSS 20B identifier is unavailable.")
            return explicit
        if DEFAULT_MODEL in ids:
            return DEFAULT_MODEL
        if len(ids) != 1:
            raise Blocked("Load GPT-OSS 20B. If several are listed, set ROCKET_MODEL_ID.")
        return ids.pop()

    def propose(self, prompt, values):
        check_patch(values)
        if type(prompt) is not str or not 1 <= len(prompt.strip()) <= 600:
            raise Blocked("Describe a change in 1–600 characters.")
        model = self.identify()
        body = {
            "model": model, "stream": False, "temperature": 0, "max_tokens": 1536,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": json.dumps(
                             {"current": values, "request": prompt.strip()})}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "rocket_changes", "strict": True, "schema": SCHEMA}},
        }
        result = self._request("/v1/chat/completions", body)
        try:
            choice = result["choices"][0]
            if choice["finish_reason"] != "stop":
                raise Blocked("Incomplete response from GPT-OSS. Please retry.")
            message = choice["message"]
            text = message["content"]
            if message.get("tool_calls") or message.get("refusal") or type(text) is not str:
                raise Blocked("Expected one JSON control proposal.")
        except (KeyError, TypeError, IndexError, AttributeError) as exc:
            raise Blocked("Unexpected chat response from LM Studio.") from exc
        return model, validate_deltas(parse_json(text))
