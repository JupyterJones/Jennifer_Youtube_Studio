import base64
import requests
from icecream import ic
from sys import argv 

def get_image_caption(image_path):
    with open(image_path, "rb") as image_file:
        encoded_image = base64.b64encode(image_file.read()).decode("utf-8")

    payload = {
        "model": "LLaVA",
        "prompt": "Describe this image",
        "image": encoded_image,
        "stream": False
    }

    response = requests.post(
        "http://localhost:11434/api/generate",
        json=payload,
        headers={"Content-Type": "application/json"}
    )

    ic(response.status_code)
    ic(response.json())
if __name__=="__main__":
    # Example usage
    IMAGE = argv[1]
    get_image_caption(IMAGE)
