import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
import json

def load_screenshot(screenshot_path):
    with open(screenshot_path,"rb") as file:
        image = file.read()
        return image

def locate_name_field(client, screenshot_path):

    image_bytes = load_screenshot(screenshot_path)

    #package the image byttes with their format
    image_part = types.Part.from_bytes(data=image_bytes, mime_type="image/png")

    #send the prompt and image to the model
    prompt = (
    "Locate the center of the Full name text input. "
    "Return only a JSON object with keys x and y. "
    "Use normalized coordinates from 0 to 1000 on each axis. "
    "x is the horizontal position, increasing to the right. "
    "y is the vertical position, increasing downward. "
    "The top-left corner is x=0, y=0. "
    "If the input is not visible, return null for both coordinates."
)
    response = client.models.generate_content(model = "gemini-3.1-flash-lite", contents=[prompt,image_part])

    
    #Geimini is mapping the screenshot with a scale of 0-1000 so instead of being able to use the normal coordinates
    #for our 1280 x 640 image we have to do some arithmetics before being able to use the coordinates as accurate screenshot pixels.
    point = json.loads(response.text)

    #if statement to check whether the response gave us a correct point
    if point["x"] is None or point["y"] is None:
        return None
    else: 
        width = 1280 #w and h of the screenshots we take
        height = 720
        pixel_x = round(point["x"] / 1000 * width)
        pixel_y = round(point["y"] / 1000 * height)
        return pixel_x, pixel_y



if __name__ == "__main__":

    #load the api key
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    print(bool(api_key))

    #creates the client used to communicate with google
    client = genai.Client(api_key=api_key)

    screenshot_path = "artifacts/practice_form.png"
    
    position = locate_name_field(client,screenshot_path)
    print(position)

    client.close()

