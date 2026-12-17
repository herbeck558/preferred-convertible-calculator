# 📊 Advanced Convertible Preferred Stock Modeler

A web-based financial analytics application built with **Python** and **Streamlit**. This dashboard helps investors model complex conversion collar thresholds, visualize total return curve profiles, calculate accurate cash flow IRR/CAGR metrics, and use a secure LLM text parser to automatically pull asset variables from SEC filings.

---

## 🛠️ Local Installation & Development Guide

Follow these steps to run the analytics application on your local computer.

### 1. Clone or Download the Project
Clone the repository and enter its folder:
```bash
git clone https://github.com/herbeck558/preferred-convertible-calculator.git
cd preferred-convertible-calculator
```

### 2. Set Up a Virtual Environment (Recommended)
Isolate your package dependencies to keep your system clean:
```bash
# Create the virtual environment
python -m venv venv

# Activate the virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows (Command Prompt):
venv\Scripts\activate
# On Windows (PowerShell):
.\venv\Scripts\Activate.ps1
```

### 3. Install Package Dependencies
Install the required financial math, charting, and streaming libraries using pip:
```bash
pip install -r requirements.txt -r requirements-dev.txt
```

### 4. Create the Local Secrets File
The application requires a secure runtime token file to interact with the Hugging Face Serverless Inference API without exposing keys inside public code. 

Create a hidden folder named `.streamlit` and add a `secrets.toml` file inside it:
```bash
mkdir .streamlit
touch .streamlit/secrets.toml
```

Open `.streamlit/secrets.toml` in your text editor and add your Hugging Face API key exactly like this:
```toml
# .streamlit/secrets.toml
HF_TOKEN = "hf_YOUR_ACTUAL_FREE_READ_TOKEN_HERE"
```
*(Note: You can get a free read-only API token by registering an account at [huggingface.co](https://huggingface.co) and navigating to Settings -> Access Tokens).*

### 5. Run checks
```bash
python -m ruff check app.py convertible_model.py scripts tests
python -m pytest
```

### 6. Launch the Local Application Server
Run the Streamlit execution engine to spin up your browser-based application interface:
```bash
streamlit run app.py
```
The console will output a local network address (typically `http://localhost:8501`). Open this URL in any browser to interact with the application.

---

## 🚀 Production Deployment Guide (Streamlit Community Cloud)

You can host this tool on the web completely for free so other users can access it without executing terminal commands.

### 1. Connect the existing GitHub repository
The production source is the `main` branch of this repository:
[`herbeck558/preferred-convertible-calculator`](https://github.com/herbeck558/preferred-convertible-calculator).
Do not upload local secrets such as `.streamlit/secrets.toml`.

The app is already deployed at
[`preferred-convertible-calculator.streamlit.app`](https://preferred-convertible-calculator.streamlit.app/).
To deploy or reconnect it, choose this repository, the `main` branch, and `app.py` as the entry point.

### 2. Connect to Streamlit Community Cloud
1. Navigate to [share.streamlit.io](https://streamlit.io) and log in using your GitHub account permissions.
2. Select the existing app or click **"Create app"** if it is no longer configured.
3. Select this repository, branch `main`, and main file path `app.py`.

### 3. Configure Production Cloud Secrets
To ensure the LLM text parser works on your live web address, you must inject your API key into Streamlit's encrypted cloud workspace container:

1. Before clicking deploy, click on the **"Advanced settings..."** button on the deployment configuration page (or click the gear settings icon on your dashboard app panel later).
2. Find the **"Secrets"** text area section.
3. Paste your key configuration properties exactly as formatted below:
   ```toml
   HF_TOKEN = "hf_YOUR_ACTUAL_FREE_READ_TOKEN_HERE"
   ```
4. Click **"Save"**.

### 4. Finalize Deployment
Click the **"Deploy!"** button. Streamlit will instantly provision an isolated engine container, download the libraries from `requirements.txt`, inject your `HF_TOKEN` securely into the background runtime framework, and publish your secure live tracking link.

## 🔍 Features & Operational Workflow

### Development and CI

Pull requests run automated linting, unit tests on Python 3.11 and 3.12, Python syntax checks,
and JSON catalog validation. Dependabot checks for Python dependency and GitHub Actions updates
weekly. See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for the branch workflow and required GitHub
repository settings.

### Curated Convertible Offering Catalog
The app loads model-ready profiles from [`data/convertible_profiles.json`](./data/convertible_profiles.json). Only reviewed profiles with a future mandatory conversion date are selectable; profiles whose mandatory conversion date has passed are hidden. This date-based rule cannot detect early redemptions or conversions. The file currently includes the hand-curated GOOGN, METAM, and KKR profiles. Update its `updated_at` date when changing the curated profiles.

A scheduled GitHub Action runs [`scripts/update_sec_candidates.py`](./scripts/update_sec_candidates.py) every Monday. It searches only the previous 30 days of Form 8-K filings for "Certificate of Designations," checks the filing and exhibits for mandatory convertible preferred stock, and records nearby prospectus links in [`data/sec_candidates.json`](./data/sec_candidates.json). These are review leads, not active or model-ready profiles; the workflow never adds them to the selectable catalog automatically. The sidebar shows the last scan and pending candidates. Review filing terms, add complete model parameters to `convertible_profiles.json`, update its `updated_at`, and mark reviewed candidate rows in `sec_candidates.json` as appropriate.

To enable the workflow, add a repository Actions secret named `SEC_CONTACT_EMAIL` with the contact email used in the SEC User-Agent. Ensure GitHub Actions are enabled and the workflow token may write repository contents. The workflow can also be started manually from the repository's **Actions** tab.

### Maturity and Distribution Schedule
Preset profiles include a maturity date and next ex-dividend date. For custom profiles, enter both dates to calculate remaining quarterly distributions. The dashboard displays the maturity date, upcoming ex-dividend date, and calculated quarter count.

### Parallel Scenario Analysis Table
Located at the bottom of the interface workspace under **Step 3**, this financial matrix maps portfolio metrics across multiple simultaneous price targets. The framework scales points to display:
*   A **-30% and -15% market stress-test** configuration.
*   The **exact inflection barriers** of the underlying structural lower floor and upper cap collar walls.
*   **Outperformance trajectories (+15% / +30%)**, mapping out changing conversion ratio adjustments, absolute holding returns, and compounded annualized internal rate of return variations simultaneously.

### Meta Platforms 6.50% Series A Mandatory Convertible

The Meta preset uses depositary-share ticker **METAM** and underlying common-stock ticker **META**. Its modeled terms are a $50 liquidation preference, a 6.50% annual dividend ($3.25 per year, paid quarterly in this model), a maximum conversion rate of 0.0800 shares, and a minimum conversion rate of 0.0681 shares. At maturity, the preferred converts to shares; the model does not treat the $50 liquidation preference as a cash redemption.

The conversion rate is modeled against the 20-day VWAP at maturity:

* At or below $625.00, the rate is 0.0800 shares.
* Between $625.00 and $734.2144, the rate is $50 divided by the VWAP, yielding $50 of stock value within this interval.
* At or above $734.2144, the rate is 0.0681 shares. There is no dollar cap on the stock value above this threshold.
