## Goal

So far I have been able to take a browser screenshot and describe it using two very simple functions in observe.py and vision.py. However, the browser window I am using is the example.com window so there isn't much there to begin with, but the start is promising.

## Implementation

Observe.py is a very simply script that opens the web browser and takes a screenshot of the very first page.
Vision.py is a little more complex, only because I am now using the free gemini api to get a description of the screenshot I took from observe.py.

## Result

So far the requests we are making to the gemini api are succeeded and the description is matching the screenshot.

## Limitation

This is very early, I am still using example.com and so I have no visible controls and no actions to take on the page.