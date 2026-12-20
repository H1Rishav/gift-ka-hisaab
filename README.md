# Gift ka Hisaab

Shaadi ho gayi. Ab gifts ka kya?

Gift ka Hisaab helps a newly married couple sort the pile of wedding gifts:
**Rakho** (keep), **Aage do** (pass on), **Becho** (sell) or **Daan** (donate).
Snap a photo, say who gave it, and Hisaab Didi (an AI agent) does the rest.
It never suggests passing a gift back to the family that gave it.

Built for WeMakeDevs Winter Hacks (Bharat Builds Tour, Dec 2026) on AWS.

## What it does

- **Photo → gift card.** Amazon Nova 2 Lite reads the photo: item, brand, colour, litres, sealed or not, typical price. It asks a short question when something is missing ("Yeh cooker kitne litre ka hai?").
- **Say it, don't type it.** "Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya." One voice note fills the item, the giver and sealed-or-opened. Speech is transcribed by Mistral Voxtral on Amazon Bedrock (Hindi in Devanagari, brands in English), names are stored in English letters (बुआ जी → Bua ji), and Didi asks only what you didn't say, which you can answer by voice too. Replies are spoken by Amazon Polly's Kajal voice.
  *Why not Amazon Transcribe?* AWS free-plan accounts are blocked from Transcribe by an organisation policy, so speech goes through Bedrock instead. The browser's own captions are a backup if the network call fails.
- **Room scan.** Photos of the kitchen and almirah plus a spoken description. Nova notes what is already there and in what state (e.g. 2 red sarees, a worn-out 3 L cooker), how much space is free, and colour ideas, then asks 3 questions. The answers count: "microwave nahi hai" adds a microwave to what the home needs.
- **Fair sorting by rules, not vibes.** Code decides keep/pass on/sell/donate from duplicates, what is already at home, free space, household size (5 L + 3 L cookers for a joint family), value per litre or per piece, quality, closeness of the giver (never sell Nani's gift) and resale value. The AI only describes and explains.
- **The pile updates itself.** Every new gift re-sorts the pile. If a better cutlery set arrives, the older one moves from Rakho to Aage do, and the card says why ("La Opala dinner set rakh rahe hain, kyunki woh 35 pieces ka hai, isme sirf 18"). If a new mixer replaces a worn one in the kitchen scan, Didi lists the old one under "Ghar ka purana saamaan" to sell or donate.
- **Shaadi season calendar.** Festivals from Dec 2026 to Apr 2027 are preloaded. Add a function (Mausi ji ka griha pravesh), answer 3+ questions (who's coming, how close, nuclear or joint family, budget) and get the best gift from the pile, excluding anything from the host's or guests' families, and anything already given to them.
- **Donate with directions.** Hand-checked options (Goonj, Share At Door Step) for Delhi, Mumbai, Bengaluru, Hyderabad and Pune, plus live Amazon Location search with drive time from home.
- **Sell listing.** A resale listing that never mentions who gave the gift.
- **Hisaab Didi agent.** Strands Agents + Nova 2 Lite with 12 tools: it sorts the pile, adds events, suggests gifts, finds donation places and writes listings.
- Works the same on phones, iPads and laptops: take a photo or upload from the gallery, tap-to-talk mic.

## Architecture

```
Phone / iPad / laptop browser
   │  website (React)                 sign in
   ├──────────────► AWS Amplify Hosting
   ├──────────────► Amazon Cognito (user pool)
   │  API calls with the Cognito token
   ▼
AWS Lambda (Python, function URL) ── Strands Agents ── Amazon Bedrock: Nova 2 Lite
   │                                                   Amazon Bedrock: Voxtral (speech to text)
   │                                                   Amazon Polly (Kajal, neural)
   │                                                   Amazon Location (places + routes)
   ├── Amazon DynamoDB (gifts, family, rooms, events)
   └── Amazon S3 (photos and voice notes, uploaded directly with signed links)
```

Everything is pay-per-use, so it runs on the AWS free credits. Infrastructure is one AWS SAM template (`template.yaml`).

## Run it on your laptop (no AWS needed)

```bash
# API with mock AI, demo login and local files
cd backend
python3 local_server.py          # http://localhost:8787

# Website (new terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173
```

Sign in with any email and password (demo mode). Tests: `cd backend && python3 -m pytest -q`.

## Test it like a real couple

`tools/test_kit/run.py` puts 20 real gift photos (Wikimedia Commons, credited) and Polly-spoken
Hindi and English voice notes, some with fan noise, through the live app: room scans, voice add,
Didi's questions answered by voice, sorting, a shaadi gift plan, 4 voice questions to Didi, resale,
donation and Didi's voice. It writes `tools/test_kit/out/report.html` with every photo, voice note,
transcript, decision and timing. See the top of the script for options.

```bash
python3 tools/test_kit/run.py            # against the deployed app (AWS CLI logged in)
python3 tools/test_kit/run.py --local    # against local_server.py
```

## Deploy to AWS

Follow [docs/AWS_SETUP.md](docs/AWS_SETUP.md), step by step.

## Credentials to the tester account (to understand the application and how it works)
Email: didi.test.1220-0945@example.com
Password: Hisaab-2a857fb1
(This is not anybody's email and password and is just been provided for testing)

## Project layout

```
template.yaml        AWS SAM: Cognito, DynamoDB, S3, Lambda function URL, IAM
samconfig.toml       deploy defaults (stack gift-ka-hisaab, ap-southeast-2 Sydney)
amplify.yml          Amplify Hosting build for the frontend folder
backend/app/         handler (routes), services, rules (decisions), ai (Nova),
                     agent (Strands), voice (Voxtral/Polly), places (Location),
                     translit (Devanagari names to English letters)
backend/tests/       rule and end-to-end API tests
tools/test_kit/      20-gift test with real photos and voice notes
frontend/src/        React app: pages, illustrations (art/), components, lib
```

## AI tools used

Code and illustrations were written with help from Claude (Anthropic), as allowed by the hackathon rules.
