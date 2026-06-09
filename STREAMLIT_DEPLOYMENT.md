# Deploying the Investment Committee Agent with GitHub and Streamlit

These steps assume you want to host the app on Streamlit Community Cloud and share the link with recruiters.

## 1. Create a GitHub Repository

1. Go to <https://github.com/new>.
2. Name the repo something clear, for example `investment-committee-agent`.
3. Choose `Public` if you want recruiters to see the code.
4. Create the repo without adding a README, `.gitignore`, or license from GitHub. The project already includes the deployment files.

## 2. Upload or Push the Files

The files to upload are everything inside this folder:

```text
investment-committee-agent/
  streamlit_app.py
  server.py
  requirements.txt
  .streamlit/config.toml
  README.md
  STREAMLIT_DEPLOYMENT.md
  .gitignore
```

If you use Git locally:

```bash
cd /path/to/investment-committee-agent
git init
git add .
git commit -m "Initial Streamlit investment committee agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/investment-committee-agent.git
git push -u origin main
```

## 3. Deploy on Streamlit Community Cloud

1. Go to <https://share.streamlit.io/>.
2. Sign in with GitHub.
3. Click `Create app`.
4. Select your repository.
5. Set the branch to `main`.
6. Set the main file path to:

```text
streamlit_app.py
```

7. Click `Deploy`.

Streamlit will install `requirements.txt` and launch the app.

## 4. Optional SEC Setting

For public company SEC requests, Streamlit should use a real user agent. In Streamlit Cloud:

1. Open the app settings.
2. Go to `Secrets`.
3. Add:

```toml
SEC_USER_AGENT = "Your Name your.email@example.com"
```

The app also works without this, but SEC access is more reliable with a real contact user agent.

## 5. Share With Recruiters

Share:

- The Streamlit app URL
- The GitHub repo URL
- A short demo video
- A short description:

```text
Multi-agent investment committee workflow that accepts any public or private company,
ingests uploaded documents, runs public-source research, extracts diligence evidence,
and produces a structured IC memo with thesis, risks, challenge review, and source appendix.
```

## Security Notes

For a public demo, include sample documents and tell users not to upload confidential files. This version is intended for portfolio demonstration, not production investment advice.
