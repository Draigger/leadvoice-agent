# LeadVoice

A voice assistant that welcomes a new student, asks seven short questions in English or Hindi, and saves the answers for the team. It runs in your browser, with no phone line and no calling costs.

![LeadVoice partway through a call](docs/screenshot.png)

SkillSpring Academy and its course are made up. Edit `script.json` to use your own greeting and questions.

## What it does

- Asks for permission first and ends politely if the person says no.
- Asks one question at a time, always in the same order.
- Switches to Hindi when the person asks for it or replies in Hindi script.
- Passes payment, refund and technical questions to the team with a fixed reply.
- Saves each call and exports a spreadsheet.

The app controls the order of the call. The AI only interprets each reply, writes a short note, and adds a brief acknowledgement. If the AI fails, the person's exact words are saved.

## Run it

Needs Python 3.12 or newer. Use Chrome or Edge for speech; you can type replies in any browser.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS or Linux
pip install -r requirements.txt
uvicorn app.main:app --port 8104
```

Open http://localhost:8104 and allow the microphone. With no AI connected it runs in demo mode and saves exact words.

## Connect a free AI model

Copy `.env.example` to `.env`, then choose one:

- **Groq (fast, best for voice):** create a free key at https://console.groq.com/keys and set `GROQ_API_KEY`. Free use has request limits.
- **Ollama (offline):** install [Ollama](https://ollama.com), then run `ollama pull qwen3.5:4b`. Expect pauses of several seconds on a laptop without a good graphics card.

## Good to know

- **Privacy:** Chrome and Edge may send microphone audio to their own online speech service. Saved calls stay in `.data/` on your computer, which Git ignores. Tell people that they are speaking to an AI and that answers are saved.
- **Hindi voice:** quality depends on the voices installed on your device.
- **Real phone calls:** not included, because phone providers charge for them. `app/interview.py` holds the whole conversation and could be connected to one later.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```
