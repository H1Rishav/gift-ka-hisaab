# Gift ka Hisaab

Shaadi ho gayi. Ab gifts ka kya?

Gift ka Hisaab helps a newly married couple sort the pile of wedding gifts:
**Rakho** (keep), **Aage do** (pass on), **Becho** (sell) or **Daan** (donate).
Snap a photo, say who gave it, and Hisaab Didi (an AI agent) does the rest.
It never suggests passing a gift back to the family that gave it.

Built for WeMakeDevs Winter Hacks (Bharat Builds Tour, Dec 2026) on AWS.

## What it does

- **Photo → gift card.** Amazon Nova 2 Lite reads the photo: item, brand, colour, litres, sealed or not, typical price. It asks a short question when something is missing ("Yeh cooker kitne litre ka hai?").
- **Voice in Hindi or English.** "Yeh mixer Bua ji ne diya." Amazon Transcribe detects Hindi or Indian English; replies are spoken by Amazon Polly's Kajal voice.
- **Room scan.** Photos of the kitchen and almirah plus a spoken description. Nova notes what is already there (e.g. 3 blue kurtis), how much space is free, and colour ideas, then asks 3 questions.
- **Fair sorting by rules, not vibes.** Code decides keep/pass on/sell/donate from duplicates, free space, household size (5 L + 3 L cookers for a joint family), value per litre, closeness of the giver (never sell Nani's gift) and resale value. The AI only describes and explains.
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
   │                                                   Amazon Transcribe (hi-IN / en-IN)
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

## Deploy to AWS

Follow [docs/AWS_SETUP.md](docs/AWS_SETUP.md), step by step.

## Project layout

```
template.yaml        AWS SAM: Cognito, DynamoDB, S3, Lambda function URL, IAM
samconfig.toml       deploy defaults (stack gift-ka-hisaab, us-east-1)
amplify.yml          Amplify Hosting build for the frontend folder
backend/app/         handler (routes), services, rules (decisions), ai (Nova),
                     agent (Strands), voice (Transcribe/Polly), places (Location)
backend/tests/       rule and end-to-end API tests
frontend/src/        React app: pages, illustrations (art/), components, lib
```

## AI tools used

Code and illustrations were written with help from Claude (Anthropic), as allowed by the hackathon rules.
