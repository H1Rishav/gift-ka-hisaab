# Deploying Gift ka Hisaab to AWS, step by step

Everything here runs on the AWS free credits.

**Region:** free-plan accounts are locked to one region. This project's account uses **Asia Pacific (Sydney) ap-southeast-2**, and `samconfig.toml` is already set to it. Wherever this guide says `us-east-1`, use your account's region instead.

Time needed: about 60–90 minutes the first time.

## What connects to what

| From | To | How |
| --- | --- | --- |
| GitHub repo | Amplify Hosting | You connect them in the Amplify console; every push redeploys the website |
| Website | Lambda API | `VITE_API_URL` = the `ApiUrl` output of `sam deploy` |
| Website | Cognito login | `VITE_COGNITO_CLIENT_ID` = the `UserPoolClientId` output |
| Lambda | Bedrock (Nova 2 Lite, Voxtral), Polly, Location, DynamoDB, S3 | Automatic: the SAM template gives the Lambda role these permissions |

## 0. Tools on your laptop (WSL / Ubuntu)

```bash
# Node 22 (for the website)
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
source ~/.bashrc && nvm install 22

# Python 3.12 (Lambda runs 3.12). Check first:
python3 --version
# If it is not 3.12 on Ubuntu 22.04:
sudo add-apt-repository ppa:deadsnakes/ppa -y && sudo apt update && sudo apt install -y python3.12 python3.12-venv

# AWS CLI v2
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o awscliv2.zip
unzip -q awscliv2.zip && sudo ./aws/install && aws --version

# AWS SAM CLI
curl -L https://github.com/aws/aws-sam-cli/releases/latest/download/aws-sam-cli-linux-x86_64.zip -o sam.zip
unzip -q sam.zip -d sam-installation && sudo ./sam-installation/install && sam --version
```

## 1. Put the code on GitHub (with event-dated history)

The rules check that the repo history matches the event dates, so create the repo now and commit as you go.

```bash
cd gift-ka-hisaab
git init
git add backend template.yaml samconfig.toml .gitignore
git commit -m "Backend: Lambda API, rules, Nova, agent"
git add frontend amplify.yml
git commit -m "Frontend: React app with illustrations and animations"
git add README.md docs
git commit -m "Docs and deploy guide"
```

On github.com create a **public** repository called `gift-ka-hisaab` (no README), then:

```bash
git remote add origin https://github.com/<your-username>/gift-ka-hisaab.git
git branch -M main
git push -u origin main
```

## 2. Try it locally first (no AWS)

```bash
cd backend && python3 local_server.py
# new terminal
cd frontend && npm install && npm run dev
```

Open http://localhost:5173, sign in with any email (demo mode), add a gift, sort the pile. If this works, the AWS part is only wiring.

## 3. Protect your credits

1. AWS console → search **Budgets** → Create budget → **Zero spend budget** (or a $5 monthly cost budget) → your email → Create. This is also one of the $20 starter-credit tasks.
2. Never click **Upgrade plan**. The free plan cannot charge your card.

## 4. Check Amazon Nova 2 Lite works on your account

1. Console → **Amazon Bedrock** → **Chat / Text playground** (left menu).
2. Select model → **Amazon** → **Nova 2 Lite** → type "Hello" → Run. (Another $20 starter-credit task.)
3. If it asks you to request access, request it (Amazon models are approved instantly).
4. If you get a "throttling" or "quota" error, go to **Service Quotas → Amazon Bedrock** and check the on-demand limits for Nova 2 Lite; new accounts sometimes start at 0. Request an increase.

## 5. Give your laptop access to AWS

1. Console → **IAM** → **Users** → **Create user** → name `hisaab-dev` → Next.
2. **Attach policies directly** → tick **AdministratorAccess** → Create user. (Fine for a hackathon account; delete the user afterwards.)
3. Open the user → **Security credentials** → **Create access key** → **Command Line Interface (CLI)** → tick the confirmation → Create. Copy both keys now.
4. On your laptop:

```bash
aws configure
# AWS Access Key ID:     <paste>
# AWS Secret Access Key: <paste>
# Default region name:   us-east-1
# Default output format: json
aws sts get-caller-identity     # shows your account id = working
```

## 6. Deploy the backend (one command after the build)

From the project root (where `template.yaml` is):

```bash
sam build
sam deploy
```

`sam build` installs Strands Agents into the Lambda package. If it says your Python version does not match, either install Python 3.12 (step 0) or change `Runtime: python3.12` in `template.yaml` to your version (3.11 and 3.13 work too).

When `sam deploy` finishes it prints **Outputs**. Copy these three:

| Output | Example | Goes into |
| --- | --- | --- |
| `ApiUrl` | `https://abc123.lambda-url.us-east-1.on.aws/` | `VITE_API_URL` |
| `UserPoolClientId` | `4h3k...` | `VITE_COGNITO_CLIENT_ID` |
| `Region` | `us-east-1` | `VITE_AWS_REGION` |

Check the API is alive:

```bash
curl https://<your-api-url>/api/health
# {"ok": true, "ai": "aws", "auth": "cognito", "store": "dynamo", ...}
```

## 7. Point your local website at AWS and test everything

```bash
cd frontend
cp .env.example .env
# edit .env and paste the three values
npm run dev
```

Open http://localhost:5173 → **Naya account** → your real email → enter the 6-digit code from the email (check spam). Then test:

- **Add gift** with a real photo: Nova 2 Lite fills in the card (3–8 seconds).
- **Mic**: say "Yeh Prestige ka 5 litre cooker hai, Bua ji ne diya". Voxtral on Bedrock turns it into text in a few seconds. (Amazon Transcribe is blocked on free-plan accounts, so the app doesn't use it.)
- **Ghar → Room scan** with a kitchen photo and a description.
- **Hisaab Didi**: "Meri pile sort karo". The reply should be spoken in the Kajal voice.
- **A gift marked Daan**: shows Goonj / Share At Door Step plus map results with drive times.

## 8. Host the website on AWS Amplify

1. Console → **AWS Amplify** → **Create new app** → **GitHub** → authorize → choose `gift-ka-hisaab`, branch `main`.
2. Tick **My app is a monorepo** → root directory `frontend`.
3. Build settings are read from `amplify.yml` (it runs `npm install` and `npm run build`, output `dist`).
4. **Advanced settings → Environment variables**, add:
   - `VITE_API_URL` = your ApiUrl
   - `VITE_COGNITO_CLIENT_ID` = your UserPoolClientId
   - `VITE_AWS_REGION` = `us-east-1`
5. **Save and deploy**. After 2–4 minutes you get a link like `https://main.d1234abcd.amplifyapp.com`.

Open that link on your phone and iPad. Allow camera and microphone when asked (they only work over HTTPS, which Amplify gives you).

Optional, to only allow your website to call the API:

```bash
sam deploy --parameter-overrides AllowedOrigin=https://main.d1234abcd.amplifyapp.com
```

## 9. Show AWS in the demo video (required)

Spend 15–20 seconds on:

- **Lambda** → `gift-ka-hisaab-ApiFunction...` → Monitor → CloudWatch logs showing a request.
- **DynamoDB** → Tables → Explore items: your gifts and family.
- **S3** → the bucket → `u/.../photos/` with the uploaded gift photos.
- **Cognito** → user pool → your user.
- **Bedrock** → Nova 2 Lite (the model doing the photo reading).
- The architecture picture from the README.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| API URL returns `403 Forbidden` | Run: `aws lambda add-permission --function-name <ApiFunction name> --statement-id url-invoke --action lambda:InvokeFunction --principal "*" --invoked-via-function-url` |
| "invalid model identifier" or AccessDenied for Bedrock | Redeploy with the global profile: `sam deploy --parameter-overrides ModelId=global.amazon.nova-2-lite-v1:0`, and redo step 4 |
| `sam build` fails on `strands-agents` | Delete that line from `backend/requirements.txt` and rebuild. Hisaab Didi then uses the built-in Bedrock tool loop (same tools, same Nova model) |
| Browser shows a CORS error | `AllowedOrigin` must exactly match your Amplify URL, or leave it as `*` |
| Mic button does nothing | The site must be on HTTPS (Amplify) or localhost, and mic permission allowed |
| Verification email not arriving | Check spam. Cognito's built-in email sends up to 50 emails a day |
| Donation map results missing | The hand-checked places still show. Check the Lambda logs for Amazon Location errors |
| Anything else | Lambda → Monitor → View CloudWatch logs: every error is logged with its cause |

## What it costs

All on-demand, paid from free credits: Nova 2 Lite (fractions of a cent per photo), Voxtral (fractions of a cent per voice note), Polly (cents for the whole hackathon), Location (fractions of a cent per search), and Lambda, DynamoDB, S3 and Amplify, which are near zero at this scale. Nothing runs or bills by the hour.

After judging, `sam delete` removes the whole backend, and Amplify → App settings → Delete app removes the website.

## Test the live app with 20 gifts

From the project folder, with the AWS CLI logged in:

```bash
python3 tools/test_kit/run.py
```

It makes a test login, downloads 20 gift photos and 2 room photos (Wikimedia Commons), makes Hindi and English
voice notes with Polly, and runs every feature. Open `tools/test_kit/out/report.html` in a browser.
The last line prints the test login, so you can sign in and see the sorted pile (handy for the demo video).
Replace any photo you don't like with your own, same file name, and run again.
