#!/usr/bin/env python3

import os
import requests
import json
from icecream import ic
from sys import argv
# Constants
PROJECT_DIR = "projects"
OUTPUT_DIR = "projects"

MODEL_NAME = "mistral"
MISTRAL_API_URL = "http://localhost/11434/api/generate"
TTS_API_URL = "http://localhost:8880/v1/audio/speech"
ASSISTANT_VOICE = "bf_alice"
def generate_story(DESCRIPTION_FILE,STORY_FILE):
    # Read the description from file
    description_path = os.path.join(PROJECT_DIR, DESCRIPTION_FILE)
    with open(description_path, "r", encoding="utf-8") as file:
        description_text = file.read()

    ic("Loaded description:", description_text[:100] + "...")

    # Create the prompt for the story
    prompt = (
        "Write a short 3–4 paragraph fantasy story based on the following description:\n\n"
        f"{description_text.strip()}"
    )

    # Prepare payload
    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False
    }

    # Send request to Mistral model
    try:
        ic("Sending request to model:", MODEL_NAME)
        response = requests.post(MISTRAL_API_URL, json=payload, timeout=260)
        response.raise_for_status()
        response_data = response.json()
        story = response_data.get("response", "No response field in model output.")
        ic("Received story text (first 200 chars):", story[:200])

    except requests.exceptions.RequestException as e:
        ic("API Request Error:", str(e))
        story = f"API error: {str(e)}"
    except json.JSONDecodeError:
        ic("JSON decoding error, raw response:", response.text)
        story = f"JSON decode error. Raw response: {response.text}"
    except Exception as e:
        ic("Unexpected error:", str(e))
        story = f"Unexpected error: {str(e)}"

    # Save the story next to the description
    story_path = os.path.join(PROJECT_DIR, STORY_FILE)
    with open(story_path, "w", encoding="utf-8") as out_file:
        out_file.write(story)

    ic(f"Story saved to {story_path}")

if __name__ == '__main__':
    DESCRIPTION_FILE = argv[1]
    STORY_FILE = DESCRIPTION_FILE[:-4]+"story.txt"
    generate_story(DESCRIPTION_FILE,STORY_FILE)
