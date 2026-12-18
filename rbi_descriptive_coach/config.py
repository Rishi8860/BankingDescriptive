from __future__ import annotations

import random
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "RBI & Banking Descriptive Coach"
APP_ID = "rbi-descriptive-coach"
KEYRING_SERVICE = "rbi-descriptive-coach"
KEYRING_USERNAME = "gemini-api-key"
DEFAULT_MODEL = "gemini-3.5-flash"
MODEL_CHOICES = [
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]

EXAM_RBI = "RBI Grade B"
EXAM_IBPS = "IBPS/SBI PO"
EXAM_CHOICES = [EXAM_RBI, EXAM_IBPS]

RBI_PAPER_CHOICES = ["Economic and Social Issues", "Finance and Management", "English Writing Skills"]
IBPS_PAPER_CHOICES = ["Descriptive English"]

# Backward-compatible alias used by older call sites / tests.
PAPER_CHOICES = RBI_PAPER_CHOICES

# ---------------------------------------------------------------------------
# Detailed per-paper topic lists (aligned to the RBI Grade B syllabus)
# ---------------------------------------------------------------------------
ESI_TOPICS = [
    "National income accounting and measurement of economic growth",
    "Per capita income, GDP growth and structural transformation",
    "Inflation: types, measurement, causes and control in India",
    "Monetary policy framework and inflation targeting",
    "Fiscal policy, deficits and public debt management",
    "Union Budget and Economic Survey priorities",
    "Poverty measurement, poverty lines and multidimensional poverty",
    "Unemployment, youth unemployment and labour market reforms",
    "Inequality and inclusive growth",
    "Financial inclusion and banking access for the unbanked",
    "Agriculture: productivity, MSP, agri-marketing and farm reforms",
    "Food security and the public distribution system",
    "Industrial growth, MSMEs and manufacturing policy",
    "Services sector growth and employment",
    "Infrastructure development and investment gaps",
    "Urbanization, smart cities and urban infrastructure",
    "Migration: causes, trends and policy responses",
    "Demographic dividend, population trends and ageing",
    "Gender inequality and women-led development",
    "Health, nutrition and human capital formation",
    "Education policy and skill development",
    "Climate change commitments and sustainable development",
    "Energy transition and green finance",
    "Multiculturalism and social diversity in India",
    "Caste, gender and affirmative action policies",
    "Globalization and India's integration with the world economy",
    "International economic institutions: IMF, World Bank, WTO",
    "Trade policy, FDI and balance of payments",
    "Economic reforms since 1991 and their outcomes",
    "Digital economy, UPI and technology-led inclusion",
    "Rural development and rural entrepreneurship",
    "Public sector disinvestment and privatization debates",
]

FM_TOPICS = [
    "RBI's role and functions in the financial system",
    "Monetary policy transmission and liquidity management",
    "Basel norms: capital adequacy, leverage and liquidity standards",
    "Risk management in banks: credit, market, operational and liquidity risk",
    "Non-performing assets: causes, resolution and insolvency framework",
    "Commercial banking structure and recent reforms",
    "Development financial institutions: NABARD, SIDBI, EXIM, NHB",
    "Capital markets and SEBI's regulatory role",
    "Money market instruments: call money, T-bills, CPs, CDs",
    "Bond markets: government securities and corporate bonds",
    "Equity markets, IPOs and investor protection",
    "Derivatives: forwards, futures, options and swaps",
    "Foreign exchange markets and exchange rate regimes",
    "Financial stability and systemic risk in India",
    "UPI and real-time payment infrastructure",
    "CBDC: digital rupee design and implications",
    "Digital lending and fintech regulation",
    "Cybersecurity and fraud risk in digital banking",
    "Financial inclusion: PMJDY, microfinance and SHGs",
    "Insurance sector and IRDAI regulation",
    "Pension system and PFRDA framework",
    "NBFCs: role, regulation and recent stress episodes",
    "Corporate governance in banks and financial institutions",
    "Leadership theories and styles in organizations",
    "Motivation theories: Maslow, Herzberg, McClelland, expectancy theory",
    "Communication channels and barriers in organizations",
    "Organizational change and resistance to change",
    "Organizational culture and ethics",
    "Emotional intelligence in management",
    "Personality, perception and attitude formation",
    "Group dynamics, teams and conflict management",
    "Human resource management: recruitment, training and appraisal",
    "Decision making and problem solving in management",
    "Planning, organizing, directing and controlling functions",
]

ENGLISH_TASKS = ["Essay", "Precis writing", "Comprehension-based response"]

IBPS_TASK_TYPES = ["Formal letter", "Informal letter", "Essay"]
IBPS_LETTER_TOPICS = [
    "Complaint to bank manager about an unauthorized transaction",
    "Complaint to bank about delay in ATM/debit card issuance",
    "Letter to bank manager requesting account statement or documents",
    "Letter to bank requesting loan restructuring or EMI moratorium",
    "Application to bank for an education loan",
    "Complaint about poor banking service or staff behavior",
    "Letter to editor on rising cyber frauds in digital banking",
    "Letter to editor on inflation and rising cost of living",
    "Letter to editor on waterlogging or poor civic amenities",
    "Letter to municipal authority about garbage or sanitation issues",
    "Letter to electricity board about frequent power cuts",
    "Letter to a friend sharing exam preparation experience",
    "Letter to a friend about career choices and banking exams",
    "Letter to a younger sibling about financial discipline",
    "Letter requesting transfer of bank account to another branch",
]
IBPS_ESSAY_TOPICS = [
    "Digital banking and the future of branch banking",
    "Financial inclusion and the role of banking in rural India",
    "Role of youth in nation building",
    "Impact of artificial intelligence on jobs in India",
    "Women empowerment and economic growth",
    "Climate change, green banking and sustainability",
    "Social media: connecting or isolating society",
    "Importance of financial literacy in India",
    "Make in India, Atmanirbhar Bharat and self-reliance",
    "Cashless economy: progress, benefits and challenges",
    "Cybersecurity in an increasingly digital banking era",
    "Education loans and the rising cost of higher education",
    "Urbanization and its impact on Indian society",
    "Start-up ecosystem and entrepreneurship in India",
    "Inflation and its impact on the common man",
    "Role of banks in nation building",
    "Ethics and integrity in public life",
]

DIFFICULTIES = ["Moderate", "RBI-level difficult", "Very challenging"]
STRICTNESS_LEVELS = ["Lenient", "Standard", "Strict RBI examiner"]

# One daily question is generated per (exam, paper) pair, once per calendar day.
DAILY_PAPERS: list[tuple[str, str]] = [
    (EXAM_RBI, "Economic and Social Issues"),
    (EXAM_RBI, "Finance and Management"),
    (EXAM_RBI, "English Writing Skills"),
    (EXAM_IBPS, "Descriptive English"),
]

ENGLISH_GENERAL_TOPICS = [
    "Essays on banking reforms and the future of finance",
    "Essays on technology, AI and automation in banking",
    "Essays on economic growth, inequality and inclusive development",
    "Essays on environment, climate action and sustainability",
    "Essays on education, skills and employment",
    "Essays on digital India and internet governance",
    "Essays on social media and its impact on society",
    "Essays on ethics, integrity and public service values",
    "Precis on central banking and monetary policy passages",
    "Precis on financial markets and economic policy passages",
    "Precis on technology and society passages",
    "Precis on environment and development passages",
    "Comprehension on banking and financial inclusion passages",
    "Comprehension on economic policy and reforms passages",
    "Comprehension on contemporary social issues passages",
]


def papers_for_exam(exam: str) -> list[str]:
    return IBPS_PAPER_CHOICES if exam == EXAM_IBPS else RBI_PAPER_CHOICES


def task_profile(exam: str, paper: str, question_type: str) -> tuple[int, int, str]:
    """Return sensible (marks, suggested_time_minutes, suggested_word_range) defaults."""
    qtype = question_type.casefold()
    if exam == EXAM_IBPS:
        if "letter" in qtype:
            return 10, 15, "120-150 words"
        return 15, 20, "200-250 words"
    if "10-marker" in qtype:
        return 10, 15, "300-400 words"
    if "15-marker" in qtype:
        return 15, 20, "450-600 words"
    if "precis" in qtype:
        return 33, 20, "roughly one-third of the passage length"
    if "comprehension" in qtype:
        return 33, 20, "150-250 words"
    return 33, 25, "200-300 words"


def random_topic_and_type(exam: str, paper: str) -> tuple[str, str]:
    """Pick a random topic and question type for the given exam/paper pair."""
    if exam == EXAM_IBPS:
        question_type = random.choice(IBPS_TASK_TYPES)
        topics = IBPS_LETTER_TOPICS if "letter" in question_type.casefold() else IBPS_ESSAY_TOPICS
        return random.choice(topics), question_type
    if paper == "Economic and Social Issues":
        return random.choice(ESI_TOPICS), random.choice(["15-marker analytical", "10-marker conceptual"])
    if paper == "Finance and Management":
        return random.choice(FM_TOPICS), random.choice(["15-marker analytical", "10-marker conceptual"])
    return random.choice(ENGLISH_GENERAL_TOPICS), random.choice(ENGLISH_TASKS)


def app_data_dir() -> Path:
    path = Path(user_data_dir(APP_ID, appauthor=False))
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return app_data_dir() / "practice.db"


def ca_pdfs_dir() -> Path:
    """Directory where uploaded current-affairs PDFs are archived for future reference."""
    path = app_data_dir() / "ca_pdfs"
    path.mkdir(parents=True, exist_ok=True)
    return path
