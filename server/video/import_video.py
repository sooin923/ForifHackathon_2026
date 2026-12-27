from google import genai
import json
from jsonschema import validate

with open("recipe_schema.json", "r", encoding="utf-8") as f:
    schema = json.load(f)

client = genai.Client()

def import_video(url, id):
    interaction = client.interactions.create(
        model="gemini-helium",
        input=[
            {"type": "video", "uri": url},
            {"type": "text", "text": "비디오에서 레시피를 JSON으로 추출"}
        ],
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema
        }
    )
    output = json.loads(interaction.output_text)
    validate(instance=output, schema=schema)
    output["id"] = id
    output["source"] = "user_video"
    output["source_url"] = url
    output["schedule_steps"] = []
    return output
