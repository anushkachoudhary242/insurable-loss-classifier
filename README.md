# LossRadar – AI-Powered Insurance Loss Event Intelligence

## 1. Project Overview

LossRadar is an AI-powered news intelligence system designed to identify real-world events that could potentially lead to insurance losses.

Insurance companies need to continuously monitor news about natural disasters, fires, industrial accidents, transportation incidents, infrastructure failures and cyberattacks. Identifying these events manually across large volumes of news is time-consuming and can delay important business decisions.

LossRadar addresses this problem through an automated classification system that identifies potentially relevant insurance events, evaluates their confidence and highlights uncertain cases for human review.

The solution combines **Rule-Based Classification and Gemini AI** to make the classification process more efficient, explainable and reliable.

## 2. Problem Statement

Property and Casualty (P&C) insurance companies face challenges in identifying emerging events that could result in financial losses or insurance claims.

Some examples include:

- Natural disasters such as floods, earthquakes, hurricanes and wildfires.
- Industrial incidents such as factory fires, explosions and chemical leaks.
- Transportation incidents involving ships, aircraft and freight operations.
- Infrastructure failures such as building collapses and dam damage.
- Cyber incidents that disrupt business operations.

Traditional keyword-based monitoring systems can generate irrelevant alerts, while manual monitoring requires significant time and effort.

The key challenge is to distinguish between actual loss-causing events and unrelated news such as market updates, weather forecasts, research reports, regulatory announcements and general business news.

## 3. Proposed AI Solution

LossRadar uses a hybrid classification approach to identify potentially insurable loss events.

The system processes news articles and assigns them to one of two primary categories:

- **YES:** News describing an event that has occurred or is actively occurring and could generate an insurance loss.
- **NO:** News that does not describe a relevant loss event.

The system also assigns a confidence level and provides a reason for its decision.

### Classification Approach

**Stage 1: Rule-Based Classification**

A Python-based rule engine evaluates news content using predefined classification rules and keywords.

It handles clear cases such as confirmed fires, floods, explosions, market announcements and weather forecasts.

**Stage 2: Gemini AI Classification**

News items that cannot be confidently classified by the rule engine are passed to Gemini AI.

Gemini analyses the context of the news rather than relying only on individual keywords and returns a classification with an explanation.

**Stage 3: Human Review**

Uncertain cases or cases where the AI service is unavailable are routed for human review.

This ensures that potentially important events are not silently discarded because of classification uncertainty or API failures.

## 4. System Workflow

1. News items are provided through a CSV input file.
2. The rule-based engine processes each news item.
3. Clear YES/NO cases are classified automatically.
4. Ambiguous cases are sent to Gemini AI.
5. The system generates a prediction, confidence level, classification method and explanation.
6. Results are stored in a CSV output file.
7. The dashboard separates the results into three categories:
   - Alerts
   - Needs Review
   - Filtered Out

## 5. Key Features

- **Hybrid AI Classification:** Combines deterministic rules with Gemini AI.
- **Contextual Analysis:** Uses Gemini to interpret ambiguous news reports.
- **Confidence Assessment:** Assigns HIGH or LOW confidence to predictions.
- **Explainable Predictions:** Provides a short explanation for each classification.
- **Human-in-the-Loop:** Routes uncertain cases for manual verification.
- **Performance Evaluation:** Evaluates predictions against reference labels using accuracy, precision, recall and F1-score.
- **Disagreement Analysis:** Identifies differences between reference labels and classifier predictions.
- **Interactive Dashboard:** Provides a visual overview of alerts, review cases and filtered news.

## 6. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application and classification logic |
| Gemini API | Contextual AI-based classification |
| Rule-Based Engine | Deterministic classification of clear cases |
| CSV | Input data, labels and prediction storage |
| HTML/CSS | Dashboard interface |
| Python Requests | API communication |
| Python-dotenv | Secure environment configuration |

## 7. Evaluation Approach

The classifier is evaluated against a separately maintained set of reference labels.

The evaluation includes:

- Accuracy – Overall percentage of correct predictions.
- Precision – How many predicted loss events are actually relevant.
- Recall – How many actual loss events are successfully identified.
- F1-score – Balance between precision and recall.
- Disagreement Analysis – Investigation of cases where the classifier and reference labels differ.

For an insurance early-warning application, recall is particularly important because missing a potentially significant loss event could delay operational awareness.

However, excessive false positives can create alert fatigue and increase the workload of analysts. Therefore, the system uses a human-review mechanism for uncertain cases.

**Evaluation note:** The bundled dataset contains 30 synthetic news examples. Offline execution does not invoke Gemini, and fallback decisions must be distinguished from actual classifier predictions. The current sample evaluation is a prototype assessment, not evidence of production performance.

## 8. Business Benefits

LossRadar aims to provide the following benefits to insurance organisations:

1. **Faster Event Identification:** Helps identify potentially relevant incidents from news reports.
2. **Reduced Manual Monitoring:** Automates the initial screening of large volumes of news.
3. **Improved Prioritisation:** Separates important events from unrelated information.
4. **Better Operational Awareness:** Helps insurance teams become aware of emerging loss events.
5. **Explainable AI Decisions:** Provides reasons and confidence levels for classification.
6. **Human Oversight:** Keeps uncertain decisions available for analyst verification.

## 9. Future Enhancements

The current implementation provides the foundation for a broader insurance intelligence platform.

With further development, the following capabilities can be introduced:

- **Live News Integration:** Connect news APIs and other licensed information sources for continuous monitoring.
- **Event Information Extraction:** Extract event type, location, date, affected assets and damage information.
- **Geographical Intelligence:** Map reported incidents and identify potentially affected regions.
- **Portfolio Exposure Matching:** Connect event information with an insurer's geographical exposure and insured asset data.
- **Event Deduplication:** Identify multiple reports describing the same incident.
- **Advanced Analytics:** Track event frequency, severity indicators and emerging risk patterns.
- **Feedback-Based Improvement:** Use analyst-reviewed classifications to improve the classification rules and model performance.

## 10. Project Limitations

- The current version uses a small synthetic dataset rather than a live news feed.
- The classifier has not yet been validated against a large, independently annotated dataset.
- Gemini performance requires separate evaluation on a held-out dataset.
- The current dashboard is a local prototype.
- Portfolio exposure matching and direct insurance system integrations are not yet implemented.

LossRadar is intended as an AI-assisted event intelligence and prioritisation tool. It does not make insurance coverage decisions, determine claim eligibility or replace human assessment.

## 11. How to Run the Project

### Prerequisites

- Python 3.10 or later.
- Gemini API key for AI-based classification.

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Configure Environment Variables

Create a `.env` file in the project directory:

```env
GEMINI_API_KEY=your_gemini_api_key
MODEL_NAME=gemini-2.5-flash
```

### Run Classification

For Gemini-enabled classification:

```bash
python classifier.py
```

For offline execution:

```bash
python classifier.py --offline
```

### Run Evaluation

```bash
python evaluate.py
```

### Generate Dashboard

```bash
python dashboard.py
```

Open `dashboard.html` in your browser to view the classification results.

## 12. AI Tool Usage and Individual Contribution

AI coding tools were used as development assistance during the project, including support with code generation, refinement and documentation.

The project owner reviewed the implementation and worked on the problem definition, classification approach, business rules, evaluation methodology and overall solution design.

AI-generated suggestions and code were reviewed as part of the development process. The project owner remains responsible for understanding, validating and explaining the submitted implementation.