# LossRadar

Flags news items that describe an insurable loss event. Rules decide clear cases, Gemini decides unclear ones, and doubtful ones go to a person.

## Run
    pip install -r requirements.txt
    create .env file and add GEMINI_API_KEY="your_api_key"                           # add your Gemini API key
    python classifier.py                                                             # or: python classifier.py --offline
    python evaluate.py
    python dashboard.py                                                              # then open dashboard.html

## Files
- RUBRIC.md: what counts as a loss event
- classifier.py, evaluate.py, dashboard.py: the pipeline
- snippets.csv, labels.csv: 30 made-up sample items and their labels, written with AI help

## Current results (rules + Gemini)
All 30 sample items matched their labels: 10 decided by rules, 20 by the LLM.
This is not a measure of real-world accuracy. The set is small, written with AI help, and one rule was fixed after seeing it.

## Origin and AI use
Adapted from an earlier take-home prototype. AI coding tools wrote much of the code, including these changes.
