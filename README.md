# ApplyPilot

A Python-based AI agent that uses visual browser interaction to aassist with the overwhelming requirements of job applications.

## Overview

The job application and screening landscape nowadays is just such a mess. People like you and I looking for a job are expected to spend hours tailoring applications while companies automate their screening process. Capable people are often filtered out because they failed to active the correct "keywords" or "phrases" that HR was looking for even after doing everything asked of them. I'm fairly tired of that work, and I so I thought I would help myself by creating ApplyPilot and hopefuly help you along as well.

The goal is to automate the repetitive work of filling out forms, personalizing applications, and even creatings cover letters.

The agent will interpret browser screenshots. navigate application forms, and tailor responses using my information. This project has a secondary aim of allowing me to have hands-on experience in multimodal AI, agent orchestration, and workflow automation.

## Development Status

Early development 
— project setup and initial browser observation.
— as of 12/1 I am currently able to open a browser, take a screenshot, and use gemini api to describe the screenshot

The first milestone is to capture a browser screenshot and obtain a
structured response from a vision-capable model identifying a suitable
next action.

## Planned Capabilities

- Discover and evaluate jobs against applicant preferences and experience.
- Navigate application forms using screenshots and coordinate-based actions.
- Answer application questions using verified professional information.
- Pause when information or human judgment is required.
- Track application progress and prevent duplicate submissions.
- Verify submission outcomes using visible confirmation evidence.
- Measure reliability, execution time, and API costs.
- Feed data into a dashboard to show current applications sent, paused, or ignored.

## Technical Approach

The agent will follow an iterative cycle:

Observe → Decide → Validate → Act → Verify

Application interfaces will be interpreted visually. Structured APIs
and feeds may support job discovery.

Initial development will focus on assisted applications, with user
approval before submission. Later development will introduce autonomous
operation on supported websites where the intended automation is permitted.

## Planned Technology Stack

| Component | Technology |
| --- | --- |
| Language | Python |
| Browser interaction | Playwright |
| Visual interpretation | Vision-capable model API |
| Persistent storage | SQLite |
| Testing | pytest and controlled application forms |
| Version control | Git and GitHub |

Model selection will consider visual accuracy, cost, and data handling.

## MVP Success Criteria

- Complete a multi-step application using verified information.
- Recover from some unsuccessful interactions.
- Persist progress across interrupted sessions.
- Complete one permitted real-world application in assisted mode.
- Distinguish prepared, paused, failed, and submitted applications.
- Record useful performance and cost metrics.

## Development Approach

I am implementing this project incrementally, using AI-assisted mentorship
for concept explanations, design discussion, and code review.

The repository will document implementation decisions, experiments,
limitations, and results as development progresses.

## Author

Leon Moraes