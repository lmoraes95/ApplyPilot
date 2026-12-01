import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

def load_screenshot(screenshot_path):
    with open(screenshot_path,"rb") as file:
        image = file.read()
        return image


if __name__ == "__main__":

    #load the api key
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    print(bool(api_key))

    #creates the client used to communicate with google
    client = genai.Client(api_key=api_key)

    image_bytes = load_screenshot("artifacts/second_observation.png")

    #package the image byttes with their format
    image_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")

    #send the prompt and image to the model
    prompt = "describe the visible page and identify any visible buttons or input fields"
    response = client.models.generate_content(model = "gemini-3.1-flash-lite", contents=[prompt,image_part])

    print(response.text)
    client.close()

