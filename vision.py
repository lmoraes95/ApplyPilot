

def load_screenshot(screenshot_path):
    with open(screenshot_path,"rb") as file:
        image = file.read()
        return image


if __name__ == "__main__":
    image_bytes = load_screenshot("artifacts/second_observation.png")
    print(type(image_bytes))
    print(len(image_bytes))
