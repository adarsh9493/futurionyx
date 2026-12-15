"""Industry intelligence catalog (curated reference data, v1).

Every entry is explicitly marked as curated reference material rather than
live-verified market data or AI-generated advice. Skill names in
``required_skills`` / ``preferred_skills`` map to the canonical skills in
``services.resume.taxonomy``; the module validates that on import.
"""
from __future__ import annotations

from typing import Any

from ..resume.taxonomy import SKILLS

CATALOG_VERSION = "1.0"
CATALOG_REVIEWED = "2026-12"
SOURCE_INFO = {
    "type": "curated_reference",
    "label": "Futurionyx curated reference data (v1)",
    "basis": (
        "Compiled from publicly available occupational frameworks and certifying bodies "
        "(such as O*NET, BLS Occupational Outlook Handbook, NIST NICE, INCOSE, ISTQB, ASQ, "
        "PMI, ASCM, AHIMA, AICPA, IIBA and vendor certification programs). Curated for "
        "Futurionyx as general guidance and reviewed in December 2026. It is not live-verified "
        "market data; confirm current requirements with employers and certification bodies."
    ),
    "reviewed": CATALOG_REVIEWED,
    "version": CATALOG_VERSION,
}

_CAREER_PATH_NOTE = "Typical progression; timelines vary by employer, performance and prior experience."

INDUSTRIES: list[dict[str, Any]] = [
    # ------------------------------------------------------------------ #
    {
        "id": "automotive",
        "name": "Automotive",
        "blurb": "Vehicle systems, embedded software, validation and software-defined vehicles.",
        "summary": "Design, integrate, test and validate vehicle systems — from ECUs and embedded software to ADAS, infotainment, electric powertrains and software-defined vehicles. The field is shifting toward simulation-first validation, OTA-updatable software and cross-domain computing platforms.",
        "keywords": ["automotive", "vehicle", "in-vehicle", "can bus", "can-fd", "autosar", "ecu", "infotainment", "adas", "powertrain", "chassis", "hardware-in-the-loop", "hil", "iso 26262", "canoe", "canalyzer", "model-based", "simulink", "test bench", "software defined vehicle", "sdv", "functional safety", "hmi", "uds", "doip", "lin", "flexray"],
        "job_families": ["Validation & Test Engineering", "Systems & Integration Engineering", "Embedded & Software Engineering", "Functional Safety & Quality", "Program & Project Management"],
        "job_titles": ["Software Validation Engineer", "Systems Integration Engineer", "HIL Test Engineer", "ADAS Test Engineer", "Embedded Software Engineer", "Vehicle Systems Engineer", "Requirements Engineer", "Functional Safety Engineer", "Quality Engineer", "Program Manager"],
        "required_skills": ["Validation & Verification", "Systems Engineering", "Integration Validation", "Root Cause Analysis", "Requirements Management", "Technical Documentation"],
        "preferred_skills": ["Hardware-in-the-Loop (HIL)", "Model-Based Design", "Test Automation", "Python", "Functional Safety", "Defect Triage", "Test Management", "Agile & Scrum", "Stakeholder Communication"],
        "tools": ["CANoe / CANalyzer", "Vector VN-1630 / ValueCAN", "MATLAB / Simulink", "dSPACE HIL benches", "Python", "JIRA", "IBM DOORS / Jama", "TestRail", "Git"],
        "certifications": [
            {"name": "ISTQB Certified Tester – Foundation Level", "issuer": "ISTQB", "why": "Vendor-neutral testing vocabulary that validation teams recognize.", "level": "Foundation"},
            {"name": "INCOSE ASEP (Associate Systems Engineering Professional)", "issuer": "INCOSE", "why": "Shows systems engineering fundamentals for integration-heavy roles.", "level": "Associate"},
            {"name": "TÜV Functional Safety Engineer (ISO 26262)", "issuer": "TÜV Rheinland / TÜV SÜD", "why": "Recognized credential for functional safety engineering roles.", "level": "Professional"},
            {"name": "Certified ScrumMaster (CSM) or Professional Scrum Master I", "issuer": "Scrum Alliance / Scrum.org", "why": "Useful when applying to Agile vehicle program teams.", "level": "Foundation"},
        ],
        "experience_expectations": {
            "summary": "Validation and systems roles usually expect hands-on bench, HIL or vehicle experience and evidence of defect resolution across a full development cycle. Senior roles add technical leadership and cross-functional influence.",
            "typical_years": {"entry": "0–2 years", "mid": "3–5 years", "senior": "6–9 years", "lead": "10+ years"},
            "notes": [
                "Test automation (Python, CI-integrated benches) is increasingly expected alongside manual validation skills.",
                "Experience with requirements traceability and safety processes (ISO 26262) opens safety-critical roles.",
                "Documented measurable outcomes (coverage, defect leakage, cycle time) strengthen senior applications.",
            ],
        },
        "emerging_technologies": [
            "Software-defined vehicles (SDV) and zonal E/E architectures",
            "Over-the-air (OTA) update pipelines and automotive cybersecurity (ISO/SAE 21434)",
            "Virtual ECU and simulation-first validation (SIL/MIL)",
            "AI-assisted test generation and validation analytics",
            "ADAS/AD scenario-based validation and sensor-fusion testing",
            "Electric vehicle battery management and power electronics",
        ],
        "career_paths": [
            {"from": "Validation / Test Engineer", "to": "Senior Validation Engineer or Technical Lead", "typical_years": "2–4 years", "notes": "Deepen automation, HIL and system-level ownership; mentor peers."},
            {"from": "Validation Engineer", "to": "Systems Integration Engineer", "typical_years": "2–3 years", "notes": "Move upstream into requirements, architecture and interface definition."},
            {"from": "Test Engineer", "to": "Test Automation / HIL Specialist", "typical_years": "1–3 years", "notes": "Build scripting, bench architecture and CI-integrated test skills."},
            {"from": "Senior Engineer / Lead", "to": "Engineering Manager or Program Manager", "typical_years": "3–5 years", "notes": "Shift from technical depth toward delivery, people and stakeholder leadership."},
        ],
        "adjacent_industries": ["manufacturing", "aerospace", "software_it"],
        "roles": [
            {"title": "Software Validation Engineer", "level": "mid", "description": "Plans and executes component, system and vehicle validation, investigates defects and improves test repeatability.",
             "required_skills": ["Validation & Verification", "Software Testing", "Root Cause Analysis", "Defect Triage", "Integration Validation", "Technical Documentation"],
             "preferred_skills": ["Test Automation", "Python", "Hardware-in-the-Loop (HIL)", "Test Management", "Automotive Systems", "Requirements Management"],
             "certifications": ["ISTQB Certified Tester – Foundation Level"]},
            {"title": "Systems Integration Engineer", "level": "mid", "description": "Defines and verifies system interfaces, requirements and integrated behaviour across hardware, software and suppliers.",
             "required_skills": ["Systems Engineering", "Integration Validation", "Requirements Management", "Root Cause Analysis", "Stakeholder Communication"],
             "preferred_skills": ["Systems Architecture", "Model-Based Design", "Hardware-in-the-Loop (HIL)", "Automotive Systems", "Embedded Systems", "Validation & Verification"],
             "certifications": ["INCOSE ASEP (Associate Systems Engineering Professional)"]},
            {"title": "HIL Test Engineer", "level": "mid", "description": "Builds and operates hardware-in-the-loop benches, writes test automation and validates ECU/system behaviour.",
             "required_skills": ["Hardware-in-the-Loop (HIL)", "Validation & Verification", "Test Automation", "Automotive Systems", "Root Cause Analysis"],
             "preferred_skills": ["Model-Based Design", "Python", "Test Management", "Embedded Systems", "Hardware-Software Integration", "Requirements Management"],
             "certifications": ["ISTQB Certified Tester – Foundation Level"]},
            {"title": "ADAS / Autonomous Systems Test Engineer", "level": "senior", "description": "Validates driver-assistance and automated-driving features using scenario-based testing, data analysis and simulation.",
             "required_skills": ["Validation & Verification", "Automotive Systems", "Data Analysis", "Root Cause Analysis", "Python"],
             "preferred_skills": ["Machine Learning", "Statistical Analysis", "Test Automation", "Model-Based Design", "Systems Engineering", "Technical Documentation"],
             "certifications": ["ISTQB Advanced Level Test Analyst"]},
            {"title": "Functional Safety Engineer", "level": "senior", "description": "Leads hazard analysis, safety concepts and ISO 26262 work products for vehicle systems.",
             "required_skills": ["Functional Safety", "Risk Management", "Systems Engineering", "Reliability Engineering", "Technical Documentation"],
             "preferred_skills": ["Requirements Management", "Automotive Systems", "Quality Assurance", "Root Cause Analysis", "Validation & Verification"],
             "certifications": ["TÜV Functional Safety Engineer (ISO 26262)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "software_it",
        "name": "Software & IT",
        "blurb": "Application development, QA, cloud, DevOps and IT operations.",
        "summary": "Build, test, deploy and operate software systems and the infrastructure they run on. Hiring emphasizes demonstrated project work, Git-based collaboration, automated testing and cloud fluency; AI-assisted development is changing expectations for all levels.",
        "keywords": ["software", "developer", "full-stack", "full stack", "backend", "frontend", "front-end", "back-end", "api", "cloud", "aws", "azure", "gcp", "devops", "kubernetes", "docker", "java", "javascript", "typescript", "react", "python", "node", "microservices", "sre", "site reliability", "ci/cd", "git", "sql", "html", "css", "it support", "help desk", "system administrator", "sysadmin"],
        "job_families": ["Software Engineering", "Quality Assurance & Test Automation", "Cloud, DevOps & SRE", "IT Support & Systems Administration", "Engineering Management"],
        "job_titles": ["Software Engineer", "Senior Software Engineer", "QA Engineer", "Test Automation Engineer", "DevOps Engineer", "Cloud Engineer", "Site Reliability Engineer", "IT Support Specialist", "Systems Administrator", "Engineering Manager"],
        "required_skills": ["Software Development", "Git & Version Control", "Software Testing", "Cloud Computing", "Technical Documentation", "Troubleshooting", "Agile & Scrum"],
        "preferred_skills": ["DevOps", "CI/CD", "Kubernetes & Containers", "Software Architecture", "REST APIs", "SQL", "Python", "JavaScript", "TypeScript", "Linux", "Cloud Operations", "Test Automation"],
        "tools": ["Git / GitHub / GitLab", "Docker", "Kubernetes", "Jenkins / GitHub Actions", "AWS / Azure / GCP", "Jira / Confluence", "VS Code / JetBrains", "Postman", "Terraform", "Linux"],
        "certifications": [
            {"name": "AWS Certified Solutions Architect – Associate", "issuer": "Amazon Web Services", "why": "Widely recognized cloud architecture credential.", "level": "Associate"},
            {"name": "Microsoft Azure Fundamentals (AZ-900) / Administrator (AZ-104)", "issuer": "Microsoft", "why": "Signals Azure and identity administration fundamentals.", "level": "Entry / Associate"},
            {"name": "Certified Kubernetes Administrator (CKA)", "issuer": "Linux Foundation / CNCF", "why": "Hands-on validation for container platform roles.", "level": "Professional"},
            {"name": "ISTQB Certified Tester – Foundation Level", "issuer": "ISTQB", "why": "Common baseline for QA and test automation roles.", "level": "Foundation"},
            {"name": "Professional Scrum Master I (PSM I)", "issuer": "Scrum.org", "why": "Demonstrates Agile delivery knowledge.", "level": "Foundation"},
        ],
        "experience_expectations": {
            "summary": "Employers typically expect a portfolio or verifiable project evidence plus familiarity with collaborative engineering practices. Entry roles focus on fundamentals; senior roles expect design ownership, reliability thinking and mentoring.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "A public repository, deployed project or documented case study often matters more than specific tool checklists.",
                "QA roles increasingly require automation and CI/CD fluency.",
                "Cloud certifications help career changers demonstrate baseline knowledge, but practical projects carry more weight.",
            ],
        },
        "emerging_technologies": [
            "AI-assisted coding and agentic software development tools",
            "Platform engineering and internal developer portals",
            "Serverless and event-driven architectures",
            "FinOps and cloud cost optimization",
            "Software supply-chain security (SBOM, SLSA)",
            "Edge computing and WebAssembly",
        ],
        "career_paths": [
            {"from": "Software Engineer", "to": "Senior → Staff / Architect", "typical_years": "2–3 years per level", "notes": "Grow scope from features to systems; build design and mentoring evidence."},
            {"from": "QA / Manual Tester", "to": "Test Automation Engineer (SDET)", "typical_years": "1–2 years", "notes": "Add programming, frameworks, CI/CD and API testing."},
            {"from": "IT Support / SysAdmin", "to": "Cloud or DevOps Engineer", "typical_years": "2–4 years", "notes": "Build Linux, scripting, IaC and cloud certification evidence."},
            {"from": "Senior Engineer", "to": "Engineering Manager", "typical_years": "2–5 years", "notes": "Move from individual delivery to people, planning and stakeholder leadership."},
        ],
        "adjacent_industries": ["artificial_intelligence", "cybersecurity", "data_science"],
        "roles": [
            {"title": "Software Engineer", "level": "mid", "description": "Designs, builds, tests and maintains software services in collaboration with product and design.",
             "required_skills": ["Software Development", "Git & Version Control", "Software Testing", "Troubleshooting", "Agile & Scrum", "Technical Documentation"],
             "preferred_skills": ["Software Architecture", "REST APIs", "Cloud Computing", "CI/CD", "SQL", "Stakeholder Communication"],
             "certifications": ["AWS Certified Solutions Architect – Associate"]},
            {"title": "QA / Test Automation Engineer", "level": "mid", "description": "Owns test strategy and automation for reliable releases across web, API and mobile surfaces.",
             "required_skills": ["Software Testing", "Test Automation", "Test Management", "Defect Triage", "Root Cause Analysis", "CI/CD"],
             "preferred_skills": ["Python", "JavaScript", "Software Development", "REST APIs", "Agile & Scrum", "Technical Documentation"],
             "certifications": ["ISTQB Certified Tester – Foundation Level"]},
            {"title": "DevOps / Cloud Engineer", "level": "mid", "description": "Builds and operates cloud infrastructure, delivery pipelines and observability.",
             "required_skills": ["Cloud Computing", "DevOps", "CI/CD", "Linux", "Kubernetes & Containers", "Scripting", "Troubleshooting"],
             "preferred_skills": ["Cloud Operations", "Software Architecture", "Cybersecurity", "Network Security", "Git & Version Control", "Technical Documentation"],
             "certifications": ["AWS Certified Solutions Architect – Associate", "Certified Kubernetes Administrator (CKA)"]},
            {"title": "IT Support / Systems Administrator", "level": "entry", "description": "Keeps users, devices, identities and internal systems running securely.",
             "required_skills": ["Troubleshooting", "Customer Service", "Technical Documentation", "Linux", "Stakeholder Communication"],
             "preferred_skills": ["Network Security", "Identity & Access Management", "Cloud Computing", "Scripting", "Incident Response", "Cybersecurity"],
             "certifications": ["CompTIA A+ / Network+"]},
            {"title": "Engineering Manager", "level": "lead", "description": "Leads engineers and delivery while shaping team health, hiring and technical direction.",
             "required_skills": ["Team Leadership", "Project Management", "Stakeholder Communication", "Agile & Scrum", "Software Development", "Technical Documentation"],
             "preferred_skills": ["Budgeting & Forecasting", "Change Management", "Training & Mentoring", "Risk Management", "Software Architecture"],
             "certifications": ["Professional Scrum Master I (PSM I)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "artificial_intelligence",
        "name": "Artificial Intelligence",
        "blurb": "Machine learning, generative AI, LLM applications and MLOps.",
        "summary": "Build and deploy systems that learn from data or generate content — from predictive models to retrieval-augmented LLM applications and agentic workflows. The market rewards demonstrable projects, evaluation discipline and the ability to connect models to real business problems.",
        "keywords": ["machine learning", "deep learning", "llm", "large language model", "generative ai", "genai", "nlp", "natural language", "computer vision", "mlops", "pytorch", "tensorflow", "data scientist", "ai engineer", "ml engineer", "prompt", "rag", "agentic", "hugging face", "langchain", "model deployment", "neural network", "ai research"],
        "job_families": ["Machine Learning Engineering", "Data Science & Applied ML", "AI / LLM Application Engineering", "MLOps & AI Platform", "AI Product & Solutions"],
        "job_titles": ["Machine Learning Engineer", "Data Scientist", "AI / LLM Application Engineer", "MLOps Engineer", "AI Product Specialist", "Applied Scientist", "AI Solutions Consultant"],
        "required_skills": ["Machine Learning", "Python", "Data Analysis", "Statistical Analysis", "Technical Documentation", "Troubleshooting"],
        "preferred_skills": ["Deep Learning", "Generative AI & LLMs", "Natural Language Processing", "MLOps", "Cloud Computing", "SQL", "Software Development", "Data Engineering", "Prompt Engineering", "AI Agent Workflows", "Stakeholder Communication"],
        "tools": ["Python (scikit-learn, pandas, PyTorch)", "TensorFlow", "Hugging Face", "LangChain / LlamaIndex", "Docker", "AWS SageMaker / Azure ML / Vertex AI", "MLflow", "SQL", "Git", "Jupyter"],
        "certifications": [
            {"name": "AWS Certified Machine Learning Engineer – Associate", "issuer": "Amazon Web Services", "why": "Validates cloud ML pipeline and deployment knowledge.", "level": "Associate"},
            {"name": "Google Professional Machine Learning Engineer", "issuer": "Google Cloud", "why": "Broad ML engineering credential for cloud-based roles.", "level": "Professional"},
            {"name": "Microsoft Azure AI Engineer Associate (AI-102)", "issuer": "Microsoft", "why": "Covers Azure AI services including generative AI solutions.", "level": "Associate"},
            {"name": "Databricks Certified Generative AI Engineer Associate", "issuer": "Databricks", "why": "Focused on building and evaluating LLM applications.", "level": "Associate"},
            {"name": "DeepLearning.AI Machine Learning Specialization", "issuer": "DeepLearning.AI / Coursera", "why": "Accessible foundational course sequence for career changers.", "level": "Foundational"},
        ],
        "experience_expectations": {
            "summary": "Teams typically look for evidence you can take a model or LLM application from idea to evaluation and deployment. Research-heavy roles expect advanced degrees; applied roles value portfolios, evaluation rigor and domain knowledge.",
            "typical_years": {"entry": "0–2 years (often with portfolio or MSc)", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Be able to explain evaluation, failure modes and limitations of models you built.",
                "Domain expertise (healthcare, finance, automotive, education) is a strong differentiator when combined with applied AI skills.",
                "LLM application roles increasingly expect prompt evaluation, RAG, guardrails and cost/latency awareness.",
            ],
        },
        "emerging_technologies": [
            "Agentic AI systems and tool-using assistants",
            "Retrieval-augmented generation with evaluation and guardrails",
            "Small language models and on-device inference",
            "Multimodal models (text, image, audio, video)",
            "AI governance, model risk management and EU AI Act readiness",
            "Evaluation-driven LLMOps and observability",
        ],
        "career_paths": [
            {"from": "Data Analyst", "to": "Data Scientist → ML Engineer", "typical_years": "2–4 years", "notes": "Strengthen statistics, Python, ML fundamentals and deployed projects."},
            {"from": "Software Engineer", "to": "ML / AI Engineer → AI Architect", "typical_years": "1–3 years", "notes": "Add ML systems, data pipelines and model deployment experience."},
            {"from": "Domain expert (analyst, engineer, clinician, educator)", "to": "AI Solutions Specialist / AI Product Specialist", "typical_years": "1–2 years", "notes": "Pair domain judgment with generative AI fluency, evaluation and workflow design."},
            {"from": "Senior Data Scientist / ML Engineer", "to": "AI/ML Manager or Head of AI", "typical_years": "3–5 years", "notes": "Add delivery leadership, governance and stakeholder management."},
        ],
        "adjacent_industries": ["data_science", "software_it", "product_management"],
        "roles": [
            {"title": "Machine Learning Engineer", "level": "mid", "description": "Turns models into reliable production services, owning training, evaluation and deployment pipelines.",
             "required_skills": ["Machine Learning", "Python", "Software Development", "MLOps", "Cloud Computing", "Data Engineering", "Troubleshooting"],
             "preferred_skills": ["Deep Learning", "SQL", "CI/CD", "Kubernetes & Containers", "Software Architecture", "Statistical Analysis"],
             "certifications": ["AWS Certified Machine Learning Engineer – Associate"]},
            {"title": "Data Scientist", "level": "mid", "description": "Frames business questions as data problems, builds models and communicates evidence-based recommendations.",
             "required_skills": ["Data Science", "Machine Learning", "Statistical Analysis", "Python", "SQL", "Data Analysis", "Data Visualization", "Stakeholder Communication"],
             "preferred_skills": ["Deep Learning", "Generative AI & LLMs", "Data Engineering", "Cloud Computing", "Technical Documentation"],
             "certifications": ["DeepLearning.AI Machine Learning Specialization"]},
            {"title": "AI / LLM Application Engineer", "level": "mid", "description": "Builds LLM-powered features and agents with retrieval, evaluation and guardrails.",
             "required_skills": ["Generative AI & LLMs", "Prompt Engineering", "Python", "REST APIs", "Software Development", "AI Agent Workflows", "Troubleshooting"],
             "preferred_skills": ["Natural Language Processing", "MLOps", "Cloud Computing", "Workflow Orchestration", "Technical Documentation", "Data Engineering"],
             "certifications": ["Databricks Certified Generative AI Engineer Associate", "Microsoft Azure AI Engineer Associate (AI-102)"]},
            {"title": "MLOps Engineer", "level": "senior", "description": "Builds the platforms and pipelines that keep models reproducible, monitored and safe in production.",
             "required_skills": ["MLOps", "CI/CD", "Python", "Cloud Computing", "Kubernetes & Containers", "DevOps", "Troubleshooting"],
             "preferred_skills": ["Cloud Operations", "Data Engineering", "Machine Learning", "Software Architecture", "Linux", "Technical Documentation"],
             "certifications": ["Certified Kubernetes Administrator (CKA)", "AWS Certified Machine Learning Engineer – Associate"]},
            {"title": "AI Product Specialist / Solutions Consultant", "level": "mid", "description": "Translates business workflows into practical AI use cases, pilots and adoption plans.",
             "required_skills": ["Generative AI & LLMs", "Prompt Engineering", "AI Agent Workflows", "Stakeholder Communication", "Business Analysis", "Technical Documentation", "Change Management"],
             "preferred_skills": ["Machine Learning", "Data Analysis", "Project Management", "Training & Mentoring", "Product Management"],
             "certifications": ["AWS Certified AI Practitioner"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "healthcare",
        "name": "Healthcare",
        "blurb": "Clinical care, care coordination, health informatics and healthcare operations.",
        "summary": "Deliver patient care and run the systems around it — from bedside nursing and case management to revenue cycle, health informatics and operations. Employers expect verified licensure for clinical roles and increasing digital fluency (EHR, telehealth, data quality) across all roles.",
        "keywords": ["patient", "nursing", "registered nurse", "clinical", "hospital", "ehr", "epic", "cerner", "medicare", "medicaid", "hipaa", "bls", "acls", "care plan", "vital signs", "medical", "clinic", "physician", "pharmacy", "rehabilitation", "med-surg", "icu", "telehealth", "case manager", "care coordination", "medical coding", "revenue cycle", "healthcare"],
        "job_families": ["Nursing & Direct Patient Care", "Care Coordination & Case Management", "Healthcare Operations & Administration", "Revenue Cycle & Medical Coding", "Health Informatics & Analytics"],
        "job_titles": ["Registered Nurse", "Charge Nurse", "Case Manager", "Care Coordinator", "Healthcare Administrator", "Medical Coder", "Revenue Cycle Specialist", "Health Informatics Analyst", "Clinical Educator", "Patient Access Representative"],
        "required_skills": ["Patient Care", "Patient Assessment", "Clinical Documentation", "Electronic Health Records (EHR)", "Care Coordination", "Regulatory Compliance", "Stakeholder Communication"],
        "preferred_skills": ["Patient Education", "Infection Control", "Healthcare Compliance", "Patient Safety", "Critical Care", "Medical Coding", "Team Leadership", "Quality Assurance", "Data Analysis"],
        "tools": ["Epic", "Cerner / Oracle Health", "Meditech", "Athenahealth", "Telehealth platforms", "Pyxis medication dispensing", "Microsoft Excel", "EHR reporting dashboards"],
        "certifications": [
            {"name": "Basic Life Support (BLS)", "issuer": "American Heart Association", "why": "Required or expected for most direct-care clinical roles.", "level": "Entry"},
            {"name": "Advanced Cardiovascular Life Support (ACLS)", "issuer": "American Heart Association", "why": "Often required for acute, critical care and telemetry roles.", "level": "Clinical"},
            {"name": "Certified Case Manager (CCM)", "issuer": "Commission for Case Manager Certification", "why": "Recognized credential for care coordination and case management.", "level": "Professional"},
            {"name": "Certified Professional Coder (CPC)", "issuer": "AAPC", "why": "Standard credential for medical coding roles.", "level": "Professional"},
            {"name": "Registered Health Information Administrator (RHIA)", "issuer": "AHIMA", "why": "Supports health informatics and HIM leadership roles.", "level": "Professional"},
            {"name": "Certified Medical-Surgical Registered Nurse (CMSRN)", "issuer": "Academy of Medical-Surgical Nurses", "why": "Specialty certification for med-surg nurses.", "level": "Specialty"},
        ],
        "experience_expectations": {
            "summary": "Clinical roles require active licensure and supervised clinical experience; many employers prefer 1–2 years of acute care experience for hospital positions. Non-clinical roles value process discipline, compliance knowledge and data skills.",
            "typical_years": {"entry": "0–1 years (new graduate)", "mid": "2–4 years", "senior": "5+ years", "lead": "7+ years"},
            "notes": [
                "State licensure, BLS/ACLS and background checks are standard prerequisites for clinical roles.",
                "EHR proficiency (Epic/Cerner) is expected in most hospital and clinic settings.",
                "Quality improvement, patient safety and healthcare analytics experience creates paths into informatics and leadership.",
            ],
        },
        "emerging_technologies": [
            "AI-assisted clinical documentation and ambient scribing",
            "Telehealth and remote patient monitoring",
            "Value-based care and population health analytics",
            "Interoperability and FHIR-based health data exchange",
            "Workforce scheduling and capacity analytics",
            "Digital patient access and navigation tools",
        ],
        "career_paths": [
            {"from": "Staff RN", "to": "Charge Nurse → Nurse Manager", "typical_years": "2–5 years", "notes": "Add charge, preceptor and quality project experience."},
            {"from": "Clinical RN", "to": "Case Manager / Care Coordinator", "typical_years": "1–3 years", "notes": "Build utilization review, discharge planning and payer knowledge."},
            {"from": "Medical Coder / Biller", "to": "Revenue Cycle Analyst → Revenue Cycle Manager", "typical_years": "2–4 years", "notes": "Add analytics, denial management and process improvement."},
            {"from": "Clinical or Administrative Staff", "to": "Health Informatics Analyst", "typical_years": "2–4 years", "notes": "Combine EHR fluency with SQL, reporting and quality measurement skills."},
        ],
        "adjacent_industries": ["data_science", "product_management", "education"],
        "roles": [
            {"title": "Registered Nurse (Med-Surg / Acute Care)", "level": "mid", "description": "Delivers direct patient care, assessment, education and documentation in acute care settings.",
             "required_skills": ["Patient Care", "Patient Assessment", "Clinical Documentation", "Electronic Health Records (EHR)", "Care Coordination", "Patient Education", "Infection Control"],
             "preferred_skills": ["Critical Care", "Patient Safety", "Healthcare Compliance", "Team Leadership", "Training & Mentoring"],
             "certifications": ["Basic Life Support (BLS)", "Advanced Cardiovascular Life Support (ACLS)", "Certified Medical-Surgical Registered Nurse (CMSRN)"]},
            {"title": "Care Coordinator / Case Manager", "level": "mid", "description": "Coordinates care transitions, resources and payer requirements for patients and families.",
             "required_skills": ["Care Coordination", "Patient Assessment", "Healthcare Compliance", "Clinical Documentation", "Stakeholder Communication", "Electronic Health Records (EHR)"],
             "preferred_skills": ["Patient Education", "Patient Safety", "Medical Coding", "Data Analysis", "Negotiation", "Quality Assurance"],
             "certifications": ["Certified Case Manager (CCM)"]},
            {"title": "Healthcare Administrator / Operations Manager", "level": "senior", "description": "Runs clinic or hospital operations: budgets, staffing, quality, compliance and service delivery.",
             "required_skills": ["Operations Management", "Budgeting & Forecasting", "Team Leadership", "Regulatory Compliance", "Stakeholder Communication", "Data Analysis", "Quality Assurance"],
             "preferred_skills": ["Project Management", "Process Improvement", "HR Operations", "Reporting & Dashboards", "Healthcare Compliance", "Change Management"],
             "certifications": ["Lean Six Sigma Green Belt – Healthcare", "FACHE (Fellow of the American College of Healthcare Executives)"]},
            {"title": "Medical Coder / Revenue Cycle Specialist", "level": "mid", "description": "Translates clinical documentation into accurate codes and supports clean claims and reimbursement.",
             "required_skills": ["Medical Coding", "Healthcare Compliance", "Clinical Documentation", "Electronic Health Records (EHR)", "Excel & Spreadsheets", "Data Analysis", "Technical Documentation"],
             "preferred_skills": ["Accounts Payable & Receivable", "Patient Education", "Quality Assurance", "Regulatory Compliance", "Stakeholder Communication"],
             "certifications": ["Certified Professional Coder (CPC)", "Registered Health Information Administrator (RHIA)"]},
            {"title": "Healthcare Data / Informatics Analyst", "level": "mid", "description": "Turns clinical and operational data into quality, safety and efficiency insights.",
             "required_skills": ["Data Analysis", "SQL", "Reporting & Dashboards", "Electronic Health Records (EHR)", "Healthcare Compliance", "Stakeholder Communication"],
             "preferred_skills": ["Python", "Statistical Analysis", "Clinical Documentation", "Data Engineering", "Technical Documentation", "Quality Assurance"],
             "certifications": ["Registered Health Information Administrator (RHIA)", "Certified Health Data Analyst (CHDA) – AHIMA"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "finance",
        "name": "Finance & Accounting",
        "blurb": "Accounting, FP&A, audit, tax, accounts payable/receivable and financial analysis.",
        "summary": "Measure, report and safeguard organizational performance — through accounting operations, financial planning and analysis, audit, tax and treasury. Automation and AI are absorbing routine reconciliation work, raising the value of analytical review, controls judgment and business partnering.",
        "keywords": ["accounting", "financial", "gaap", "ifrs", "audit", "tax", "payroll", "general ledger", "ledger", "reconciliation", "accounts payable", "accounts receivable", "cpa", "budget", "forecast", "banking", "credit", "underwriting", "investment", "portfolio", "loan", "treasury", "month-end close", "quickbooks", "sap", "fp&a", "bookkeeping", "invoicing"],
        "job_families": ["Accounting & Controllership", "Financial Planning & Analysis", "Audit & Risk", "Tax", "Accounts Payable / Receivable & Shared Services"],
        "job_titles": ["Staff Accountant", "Senior Accountant", "Accounting Manager", "Financial Analyst", "Senior Financial Analyst", "Internal Auditor", "Tax Accountant", "Accounts Payable Specialist", "Accounts Receivable Specialist", "Controller"],
        "required_skills": ["Financial Reporting", "Account Reconciliation", "Accounting Operations", "Excel & Spreadsheets", "Regulatory Compliance", "Data Analysis", "Stakeholder Communication"],
        "preferred_skills": ["Budgeting & Forecasting", "Financial Analysis", "Audit", "Tax Compliance", "Cost Accounting", "Accounts Payable & Receivable", "ERP Systems", "SQL", "Reporting & Dashboards", "Risk Management"],
        "tools": ["Excel / Google Sheets", "QuickBooks", "SAP S/4HANA", "Oracle NetSuite", "Workday Financials", "Power BI / Tableau", "SQL", "Bloomberg Terminal (markets roles)"],
        "certifications": [
            {"name": "Certified Public Accountant (CPA)", "issuer": "AICPA / State Boards of Accountancy", "why": "The core credential for accounting and audit careers in the US.", "level": "Professional"},
            {"name": "Certified Management Accountant (CMA)", "issuer": "Institute of Management Accountants", "why": "Strong fit for corporate accounting and FP&A roles.", "level": "Professional"},
            {"name": "CFA Charterholder", "issuer": "CFA Institute", "why": "Key credential for investment analysis and portfolio roles.", "level": "Professional"},
            {"name": "Certified Internal Auditor (CIA)", "issuer": "Institute of Internal Auditors", "why": "Recognized credential for internal audit and controls roles.", "level": "Professional"},
            {"name": "Enrolled Agent (EA)", "issuer": "Internal Revenue Service", "why": "Tax specialization credential for tax preparation and representation.", "level": "Professional"},
            {"name": "FPAC (Certified Corporate FP&A Professional)", "issuer": "Association for Financial Professionals", "why": "Signals FP&A-specific planning and analysis expertise.", "level": "Professional"},
        ],
        "experience_expectations": {
            "summary": "Public accounting and larger employers often prefer CPA-track candidates and 2–4 years of relevant experience for senior roles. FP&A values budgeting, forecasting and business-partnering evidence; AP/AR roles offer a practical entry point with clear progression.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Month-end close ownership, audit preparation and process improvement evidence stand out.",
                "Excel modeling plus SQL/Power BI is an increasingly common differentiator.",
                "Regulatory and standards knowledge (GAAP/IFRS, SOX, tax rules) must be current for your jurisdiction.",
            ],
        },
        "emerging_technologies": [
            "AI-assisted close, reconciliation and anomaly detection",
            "Continuous accounting and near-real-time reporting",
            "ESG and sustainability reporting standards (ISSB, CSRD)",
            "RPA and Power Query workflow automation",
            "Digital assets and cryptocurrency accounting",
            "Embedded analytics inside ERP platforms",
        ],
        "career_paths": [
            {"from": "Staff Accountant", "to": "Senior Accountant → Accounting Manager → Controller", "typical_years": "2–3 years per step", "notes": "Build close ownership, technical accounting and review skills."},
            {"from": "AP / AR Specialist", "to": "Senior AP/AR → Shared Services Lead / Accounting Supervisor", "typical_years": "2–4 years", "notes": "Add reconciliation, process improvement and ERP depth."},
            {"from": "Financial Analyst", "to": "Senior Analyst → FP&A Manager → Finance Director", "typical_years": "2–4 years per step", "notes": "Move from reporting to forecasting, business partnering and decision support."},
            {"from": "Auditor", "to": "Senior Auditor → Audit Manager / Internal Audit Lead", "typical_years": "2–4 years per step", "notes": "Deepen risk assessment, data analytics and stakeholder management."},
        ],
        "adjacent_industries": ["data_science", "product_management", "manufacturing"],
        "roles": [
            {"title": "Senior Accountant", "level": "senior", "description": "Owns general ledger accuracy, month-end close, reconciliations and reporting.",
             "required_skills": ["Financial Reporting", "Account Reconciliation", "Accounting Operations", "Excel & Spreadsheets", "Audit", "Regulatory Compliance"],
             "preferred_skills": ["Budgeting & Forecasting", "ERP Systems", "Tax Compliance", "Cost Accounting", "Data Analysis", "Technical Documentation"],
             "certifications": ["Certified Public Accountant (CPA)", "Certified Management Accountant (CMA)"]},
            {"title": "Financial Analyst (FP&A)", "level": "mid", "description": "Builds budgets, forecasts and variance analysis to guide business decisions.",
             "required_skills": ["Financial Analysis", "Budgeting & Forecasting", "Financial Reporting", "Excel & Spreadsheets", "Data Analysis", "Stakeholder Communication", "Reporting & Dashboards"],
             "preferred_skills": ["SQL", "ERP Systems", "Business Intelligence", "Strategic Planning", "Technical Documentation"],
             "certifications": ["FPAC (Certified Corporate FP&A Professional)", "Certified Management Accountant (CMA)"]},
            {"title": "Auditor (Internal / External)", "level": "mid", "description": "Evaluates controls, financial statements and risk; documents findings and recommendations.",
             "required_skills": ["Audit", "Financial Reporting", "Regulatory Compliance", "Risk Management", "Account Reconciliation", "Stakeholder Communication"],
             "preferred_skills": ["Data Analysis", "Security Compliance", "SQL", "Cost Accounting", "Technical Documentation"],
             "certifications": ["Certified Internal Auditor (CIA)", "Certified Public Accountant (CPA)"]},
            {"title": "Accounts Payable / Receivable Specialist", "level": "entry", "description": "Processes invoices, payments and collections with accurate records and vendor/customer communication.",
             "required_skills": ["Accounts Payable & Receivable", "Account Reconciliation", "Accounting Operations", "Excel & Spreadsheets", "ERP Systems", "Stakeholder Communication"],
             "preferred_skills": ["Vendor & Supplier Management", "Customer Service", "Data Analysis", "Regulatory Compliance", "Technical Documentation"],
             "certifications": ["Certified Accounts Payable Professional (CAPP) – IOFM"]},
            {"title": "Tax Accountant", "level": "mid", "description": "Prepares and reviews tax filings and supports tax planning and compliance.",
             "required_skills": ["Tax Compliance", "Financial Reporting", "Accounting Operations", "Regulatory Compliance", "Excel & Spreadsheets", "Data Analysis"],
             "preferred_skills": ["Audit", "Cost Accounting", "ERP Systems", "Technical Documentation", "Stakeholder Communication"],
             "certifications": ["Certified Public Accountant (CPA)", "Enrolled Agent (EA)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "manufacturing",
        "name": "Manufacturing",
        "blurb": "Production, quality, lean operations, maintenance and supply chain.",
        "summary": "Plan, produce and improve physical products — through production supervision, process and quality engineering, maintenance, planning and supply chain. Employers value evidence of measurable improvements (safety, quality, delivery, cost) and hands-on problem solving.",
        "keywords": ["manufacturing", "production", "assembly", "lean", "six sigma", "plant", "shop floor", "oee", "quality control", "iso 9001", "supply chain", "inventory", "cnc", "welding", "maintenance", "warehouse", "logistics", "kaizen", "5s", "production supervisor", "operations", "machining", "fabrication", "supplier", "shipping", "receiving"],
        "job_families": ["Production & Operations Leadership", "Manufacturing / Process Engineering", "Quality Engineering", "Supply Chain & Planning", "Maintenance & Reliability"],
        "job_titles": ["Production Supervisor", "Manufacturing Engineer", "Process Engineer", "Quality Engineer", "Quality Inspector", "Production Planner", "Supply Chain Analyst", "Maintenance Technician", "Continuous Improvement Specialist", "Plant Manager"],
        "required_skills": ["Manufacturing Operations", "Quality Assurance", "Root Cause Analysis", "Process Improvement", "Supply Chain Management", "Technical Documentation", "Team Leadership"],
        "preferred_skills": ["Lean Six Sigma", "Production Planning", "Equipment Maintenance", "Quality Inspection", "Inventory Management", "Warehouse Operations", "Operations Management", "ERP Systems", "Excel & Spreadsheets", "Data Analysis"],
        "tools": ["SAP ERP", "Oracle NetSuite", "Minitab", "Power BI", "CMMS (e.g., Maximo, Fiix)", "AutoCAD / SolidWorks", "Microsoft Excel", "WMS / barcode systems"],
        "certifications": [
            {"name": "Lean Six Sigma Green Belt / Black Belt", "issuer": "ASQ or IASSC", "why": "Strong signal of structured continuous-improvement capability.", "level": "Green / Black Belt"},
            {"name": "Certified Quality Engineer (CQE)", "issuer": "American Society for Quality (ASQ)", "why": "Recognized credential for quality engineering roles.", "level": "Professional"},
            {"name": "Certified Production Technician (CPT)", "issuer": "Manufacturing Skill Standards Council (MSSC)", "why": "Foundational certification for production roles.", "level": "Entry"},
            {"name": "APICS CPIM / CSCP", "issuer": "Association for Supply Chain Management (ASCM)", "why": "Core planning and supply chain credentials.", "level": "Professional"},
            {"name": "OSHA 30-Hour General Industry", "issuer": "OSHA-authorized trainers", "why": "Common safety expectation for supervisors.", "level": "Entry"},
        ],
        "experience_expectations": {
            "summary": "Supervisor and engineering roles typically expect 2–5 years of hands-on plant experience and demonstrated ability to lead cross-functional problem solving. Certifications and quantified improvement projects help candidates from adjacent industries (e.g., automotive, military, food service operations).",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Quantified improvements (scrap %, OEE, on-time delivery, safety incidents) are highly persuasive.",
                "Lean/Six Sigma tools and structured root-cause methods are expected at engineer and supervisor level.",
                "ERP and spreadsheet/data fluency is increasingly required for planning and analyst roles.",
            ],
        },
        "emerging_technologies": [
            "Industry 4.0 and IIoT-connected production lines",
            "Predictive maintenance with sensor analytics",
            "Digital twins for line and process design",
            "Collaborative robotics (cobots)",
            "AI-based computer-vision quality inspection",
            "Additive manufacturing for tooling and spare parts",
        ],
        "career_paths": [
            {"from": "Production Associate / Technician", "to": "Team Lead → Production Supervisor → Plant Manager", "typical_years": "2–4 years per step", "notes": "Build shift leadership, coaching and KPI ownership."},
            {"from": "Quality Inspector", "to": "Quality Engineer → Quality Manager", "typical_years": "2–4 years per step", "notes": "Add statistics, GD&T, CAPA and audit experience."},
            {"from": "Planner / Buyer", "to": "Supply Chain Analyst → Supply Chain Manager", "typical_years": "2–4 years per step", "notes": "Deepen forecasting, inventory strategy and ERP reporting."},
            {"from": "Process / Manufacturing Engineer", "to": "Continuous Improvement Manager or Operations Manager", "typical_years": "3–5 years", "notes": "Lead Lean transformations and capital projects."},
        ],
        "adjacent_industries": ["automotive", "aerospace", "healthcare"],
        "roles": [
            {"title": "Production Supervisor", "level": "mid", "description": "Leads a shift or line: safety, quality, delivery, cost and people development.",
             "required_skills": ["Manufacturing Operations", "Team Leadership", "Process Improvement", "Quality Assurance", "Technical Documentation", "Stakeholder Communication"],
             "preferred_skills": ["Lean Six Sigma", "Production Planning", "Equipment Maintenance", "Root Cause Analysis", "Training & Mentoring", "Excel & Spreadsheets"],
             "certifications": ["Lean Six Sigma Green Belt / Black Belt", "OSHA 30-Hour General Industry"]},
            {"title": "Manufacturing / Process Engineer", "level": "mid", "description": "Designs, improves and validates production processes, tooling and layouts.",
             "required_skills": ["Manufacturing Operations", "Process Improvement", "Root Cause Analysis", "Quality Assurance", "CAD & 3D Modeling", "Data Analysis", "Technical Documentation"],
             "preferred_skills": ["Lean Six Sigma", "Mechanical Engineering", "Production Planning", "Project Management", "Equipment Maintenance", "Statistical Analysis"],
             "certifications": ["Certified Quality Engineer (CQE)", "Lean Six Sigma Green Belt / Black Belt"]},
            {"title": "Quality Engineer / Inspector", "level": "mid", "description": "Prevents defects through inspection plans, root-cause investigation and CAPA.",
             "required_skills": ["Quality Assurance", "Quality Inspection", "Root Cause Analysis", "Quality Management", "Regulatory Compliance", "Technical Documentation", "Data Analysis"],
             "preferred_skills": ["Lean Six Sigma", "Statistical Analysis", "Manufacturing Operations", "Audit", "Reliability Engineering", "Excel & Spreadsheets"],
             "certifications": ["Certified Quality Engineer (CQE)", "Lean Six Sigma Green Belt / Black Belt"]},
            {"title": "Supply Chain / Inventory Planner", "level": "mid", "description": "Balances demand, supply and inventory to hit service and cost targets.",
             "required_skills": ["Supply Chain Management", "Inventory Management", "Production Planning", "Data Analysis", "Excel & Spreadsheets", "ERP Systems", "Stakeholder Communication"],
             "preferred_skills": ["Vendor & Supplier Management", "Warehouse Operations", "Operations Management", "Budgeting & Forecasting", "Process Improvement"],
             "certifications": ["APICS CPIM / CSCP"]},
            {"title": "Maintenance / Reliability Technician", "level": "mid", "description": "Keeps equipment reliable through preventive maintenance and fast root-cause repair.",
             "required_skills": ["Equipment Maintenance", "Troubleshooting", "Electrical Engineering", "Root Cause Analysis", "Technical Documentation"],
             "preferred_skills": ["Reliability Engineering", "Manufacturing Operations", "Mechanical Engineering", "Quality Assurance", "Process Improvement"],
             "certifications": ["Certified Maintenance & Reliability Technician (CMRT) – SMRP"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "aerospace",
        "name": "Aerospace & Defense",
        "blurb": "Aircraft, avionics, space systems, systems engineering and quality/safety assurance.",
        "summary": "Engineer, certify and sustain aircraft, spacecraft and defense systems under strict safety and regulatory regimes. Employers value systems thinking, requirements discipline, verification evidence and the ability to work within standards such as DO-178C, ARP4754A and AS9100.",
        "keywords": ["aerospace", "aircraft", "avionics", "airworthiness", "do-178", "do-254", "arp4754", "as9100", "faa", "easa", "flight test", "propulsion", "aerodynamics", "spacecraft", "satellite", "defense", "structural analysis", "systems engineering", "safety", "airline", "mro", "airframe"],
        "job_families": ["Systems Engineering", "Avionics & Embedded Software", "Test & Validation", "Quality & Airworthiness", "Program Management"],
        "job_titles": ["Aerospace Systems Engineer", "Avionics Engineer", "Embedded Software Engineer", "Flight Test Engineer", "Validation Engineer", "Quality Engineer", "Airworthiness Engineer", "Program Manager", "Stress Engineer"],
        "required_skills": ["Aerospace Engineering", "Systems Engineering", "Requirements Management", "Validation & Verification", "Risk Management", "Technical Documentation", "Root Cause Analysis"],
        "preferred_skills": ["Functional Safety", "Reliability Engineering", "Quality Management", "Project Management", "Model-Based Design", "Embedded Systems", "Mechanical Engineering", "Data Analysis", "Stakeholder Communication", "Regulatory Compliance"],
        "tools": ["MATLAB / Simulink", "IBM DOORS / Jama", "CATIA / Siemens NX", "ANSYS", "JIRA", "Windchill / PLM", "Python", "LabVIEW", "dSPACE"],
        "certifications": [
            {"name": "INCOSE ASEP (Associate Systems Engineering Professional)", "issuer": "INCOSE", "why": "Core systems engineering credential valued across aerospace programs.", "level": "Associate"},
            {"name": "AS9100 Internal Auditor", "issuer": "ASQ or Exemplar Global", "why": "Supports quality and audit roles in aerospace supply chains.", "level": "Professional"},
            {"name": "Certified Quality Engineer (CQE)", "issuer": "American Society for Quality (ASQ)", "why": "Recognized quality engineering credential.", "level": "Professional"},
            {"name": "Project Management Professional (PMP)", "issuer": "Project Management Institute", "why": "Common requirement for program and project management roles.", "level": "Professional"},
            {"name": "FAA Airframe & Powerplant (A&P) Certificate", "issuer": "Federal Aviation Administration", "why": "Required for hands-on aircraft maintenance roles.", "level": "Technical"},
        ],
        "experience_expectations": {
            "summary": "Most engineering roles expect an accredited engineering degree and 2–5 years of relevant experience; many require eligibility for security clearance or export-control compliance. Certification evidence (DO-178C, AS9100, INCOSE) differentiates candidates moving from automotive or manufacturing.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "6–10 years", "lead": "10+ years"},
            "notes": [
                "Verification and traceability discipline (requirements → tests → evidence) is central to hiring.",
                "Prior safety-critical experience (automotive functional safety, medical devices, rail) is transferable.",
                "Defense roles often require citizenship, clearance eligibility or export-control status — mention only if it applies to you.",
            ],
        },
        "emerging_technologies": [
            "Model-based systems engineering (MBSE) and digital engineering",
            "Urban air mobility and eVTOL aircraft",
            "Autonomous flight and AI-assisted mission systems",
            "Additive manufacturing of flight-critical components",
            "Satellite constellations and reusable launch systems",
            "Avionics cybersecurity (DO-326A / ED-202A)",
        ],
        "career_paths": [
            {"from": "Systems / Validation Engineer", "to": "Senior Systems Engineer → Chief Engineer / Technical Fellow", "typical_years": "3–5 years per step", "notes": "Deepen architecture, certification and technical leadership."},
            {"from": "Test Engineer", "to": "Flight Test Engineer → Test Lead", "typical_years": "2–4 years", "notes": "Add flight-test planning, instrumentation and safety-of-flight rigor."},
            {"from": "Quality Engineer", "to": "AS9100 Lead Auditor / Quality Manager", "typical_years": "2–5 years", "notes": "Gain audit, CAPA and supplier-quality experience."},
            {"from": "Engineer", "to": "Program Manager", "typical_years": "3–5 years", "notes": "Add schedule, cost, risk and customer-facing leadership."},
        ],
        "adjacent_industries": ["automotive", "manufacturing", "cybersecurity"],
        "roles": [
            {"title": "Aerospace Systems Engineer", "level": "mid", "description": "Defines requirements, architecture and interfaces; verifies integrated system behaviour.",
             "required_skills": ["Systems Engineering", "Requirements Management", "Aerospace Engineering", "Validation & Verification", "Risk Management", "Technical Documentation"],
             "preferred_skills": ["Systems Architecture", "Model-Based Design", "Stakeholder Communication", "Project Management", "Functional Safety"],
             "certifications": ["INCOSE ASEP (Associate Systems Engineering Professional)"]},
            {"title": "Aerospace Quality Engineer", "level": "mid", "description": "Assures product and process conformance to AS9100 and customer requirements.",
             "required_skills": ["Quality Management", "Quality Assurance", "Regulatory Compliance", "Root Cause Analysis", "Audit", "Technical Documentation"],
             "preferred_skills": ["Aerospace Engineering", "Reliability Engineering", "Lean Six Sigma", "Quality Inspection", "Statistical Analysis", "Manufacturing Operations"],
             "certifications": ["AS9100 Internal Auditor", "Certified Quality Engineer (CQE)"]},
            {"title": "Avionics / Embedded Software Engineer", "level": "mid", "description": "Develops and verifies embedded avionics software under DO-178C processes.",
             "required_skills": ["Embedded Systems", "C/C++", "Software Development", "Requirements Management", "Validation & Verification", "Troubleshooting"],
             "preferred_skills": ["Embedded Software", "Aerospace Engineering", "Model-Based Design", "Software Testing", "Test Automation", "Git & Version Control"],
             "certifications": ["INCOSE ASEP (Associate Systems Engineering Professional)"]},
            {"title": "Flight Test / Validation Engineer", "level": "mid", "description": "Plans and executes ground and flight tests; analyzes data and documents conformity.",
             "required_skills": ["Validation & Verification", "Data Analysis", "Aerospace Engineering", "Technical Documentation", "Root Cause Analysis", "Stakeholder Communication"],
             "preferred_skills": ["Test Management", "Hardware-Software Integration", "Python", "Systems Engineering", "Statistical Analysis", "Reporting & Dashboards"],
             "certifications": ["INCOSE ASEP (Associate Systems Engineering Professional)"]},
            {"title": "Aerospace Program / Project Manager", "level": "senior", "description": "Delivers aerospace programs on schedule, cost and quality across engineering and suppliers.",
             "required_skills": ["Project Management", "Program Management", "Stakeholder Communication", "Risk Management", "Budgeting & Forecasting", "Technical Documentation"],
             "preferred_skills": ["Aerospace Engineering", "Systems Engineering", "Vendor & Supplier Management", "Change Management", "Team Leadership"],
             "certifications": ["Project Management Professional (PMP)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "cybersecurity",
        "name": "Cybersecurity",
        "blurb": "Security operations, engineering, cloud security, GRC and offensive security.",
        "summary": "Protect systems, identities and data from threats while enabling the business. Persistent demand spans SOC analysis, security engineering, cloud security, governance/risk/compliance (GRC) and offensive testing; hands-on labs and certifications often substitute for a traditional security degree.",
        "keywords": ["cybersecurity", "cyber security", "information security", "infosec", "security analyst", "soc", "siem", "penetration", "pentest", "vulnerability", "threat", "incident response", "firewall", "zero trust", "iam", "soc 2", "iso 27001", "nist", "cissp", "security engineer", "grc", "compliance", "splunk", "crowdstrike", "wireshark", "oscp", "security+"],
        "job_families": ["Security Operations & Incident Response", "Security Engineering & Architecture", "Cloud Security", "Governance, Risk & Compliance (GRC)", "Offensive Security"],
        "job_titles": ["SOC Analyst", "Cybersecurity Analyst", "Incident Responder", "Security Engineer", "Cloud Security Engineer", "GRC Analyst", "Security Compliance Analyst", "Penetration Tester", "Security Architect"],
        "required_skills": ["Cybersecurity", "Network Security", "Security Operations", "Incident Response", "Risk Management", "Technical Documentation", "Troubleshooting"],
        "preferred_skills": ["Cloud Security", "Identity & Access Management", "Security Compliance", "Regulatory Compliance", "Linux", "Scripting", "Python", "Cloud Computing", "Stakeholder Communication"],
        "tools": ["Splunk / Microsoft Sentinel", "CrowdStrike / EDR platforms", "Wireshark", "Nessus / Qualys", "Burp Suite", "Metasploit", "Okta / Microsoft Entra ID", "Palo Alto / Fortinet firewalls", "Python", "Linux"],
        "certifications": [
            {"name": "CompTIA Security+", "issuer": "CompTIA", "why": "Common entry-level baseline for security roles and US government contractor requirements.", "level": "Entry"},
            {"name": "CompTIA CySA+", "issuer": "CompTIA", "why": "Blue-team analyst credential focused on detection and response.", "level": "Analyst"},
            {"name": "ISC2 CISSP", "issuer": "ISC2", "why": "Widely recognized senior security credential.", "level": "Professional"},
            {"name": "ISC2 CCSP", "issuer": "ISC2", "why": "Cloud security specialization.", "level": "Professional"},
            {"name": "Offensive Security Certified Professional (OSCP)", "issuer": "OffSec", "why": "Hands-on credential for penetration testing roles.", "level": "Professional"},
            {"name": "ISACA CISA", "issuer": "ISACA", "why": "Core credential for audit and GRC roles.", "level": "Professional"},
        ],
        "experience_expectations": {
            "summary": "SOC analyst roles are accessible with certifications (Security+, CySA+) and home-lab evidence; engineering and architecture roles typically expect 3–5+ years of IT/security experience. GRC roles value audit, risk and compliance backgrounds from finance or healthcare.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Hands-on labs (TryHackMe, Hack The Box, home SOC) and documented investigations matter for entry roles.",
                "Cloud security and identity expertise command a premium as organizations migrate.",
                "Many security roles require on-call or incident-response availability; clarify expectations early.",
            ],
        },
        "emerging_technologies": [
            "AI-assisted threat detection and SOC triage",
            "Zero trust architecture and identity-first security",
            "Cloud-native application protection (CNAPP)",
            "Passwordless authentication and identity governance",
            "Software supply chain and third-party risk management",
            "OT/ICS security for manufacturing and critical infrastructure",
        ],
        "career_paths": [
            {"from": "SOC Analyst (Tier 1)", "to": "Tier 2/3 Analyst → SOC Lead / Incident Responder", "typical_years": "1–3 years per step", "notes": "Deepen detection engineering, forensics and threat hunting."},
            {"from": "IT Support / Network Admin", "to": "Security Analyst → Security Engineer", "typical_years": "2–4 years", "notes": "Add Security+, SIEM hands-on work and scripting."},
            {"from": "Security Engineer", "to": "Cloud Security Engineer → Security Architect", "typical_years": "2–4 years", "notes": "Build cloud, IAM and secure-architecture depth."},
            {"from": "GRC / Audit Analyst", "to": "GRC Manager / Security Compliance Lead", "typical_years": "3–5 years", "notes": "Add frameworks, risk quantification and audit leadership."},
        ],
        "adjacent_industries": ["software_it", "artificial_intelligence", "finance"],
        "roles": [
            {"title": "SOC Analyst (Cybersecurity Analyst)", "level": "entry", "description": "Monitors alerts, triages incidents and supports containment and response.",
             "required_skills": ["Security Operations", "Incident Response", "Cybersecurity", "Network Security", "Troubleshooting", "Technical Documentation"],
             "preferred_skills": ["Security Compliance", "Identity & Access Management", "Scripting", "Cloud Security", "Stakeholder Communication"],
             "certifications": ["CompTIA Security+", "CompTIA CySA+"]},
            {"title": "Security Engineer", "level": "mid", "description": "Designs and operates security controls across network, endpoint, identity and cloud.",
             "required_skills": ["Cybersecurity", "Network Security", "Cloud Security", "Identity & Access Management", "Linux", "Scripting", "Troubleshooting"],
             "preferred_skills": ["Security Operations", "DevOps", "CI/CD", "Python", "Security Compliance", "Technical Documentation"],
             "certifications": ["CompTIA Security+", "ISC2 CISSP"]},
            {"title": "GRC / Security Compliance Analyst", "level": "mid", "description": "Manages control frameworks, risk registers, audits and security policy compliance.",
             "required_skills": ["Security Compliance", "Regulatory Compliance", "Risk Management", "Audit", "Technical Documentation", "Stakeholder Communication"],
             "preferred_skills": ["Cybersecurity", "Cloud Security", "Security Operations", "Project Management", "Data Analysis"],
             "certifications": ["ISACA CISA", "CompTIA Security+"]},
            {"title": "Penetration Tester / Offensive Security Engineer", "level": "mid", "description": "Tests applications, networks and cloud environments for exploitable weaknesses and reports risk.",
             "required_skills": ["Cybersecurity", "Network Security", "Linux", "Scripting", "Python", "Technical Documentation", "Troubleshooting"],
             "preferred_skills": ["Cloud Security", "Identity & Access Management", "Security Operations", "Incident Response", "Software Development", "Security Compliance"],
             "certifications": ["Offensive Security Certified Professional (OSCP)", "CompTIA Security+"]},
            {"title": "Cloud Security Engineer", "level": "senior", "description": "Secures cloud landing zones, workloads and identities through policy, automation and monitoring.",
             "required_skills": ["Cloud Security", "Cloud Computing", "Cybersecurity", "Identity & Access Management", "Kubernetes & Containers", "DevOps", "Security Compliance"],
             "preferred_skills": ["Network Security", "Cloud Operations", "Linux", "CI/CD", "Scripting", "Technical Documentation"],
             "certifications": ["ISC2 CCSP", "AWS Certified Security – Specialty"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "data_science",
        "name": "Data & Analytics",
        "blurb": "Data analysis, data science, analytics engineering, BI and data engineering.",
        "summary": "Turn data into decisions and reliable data products — as a data analyst, scientist, analytics engineer, BI specialist or data engineer. Every industry needs these skills, making it one of the most accessible destinations for career changers with domain expertise.",
        "keywords": ["data science", "data scientist", "data analyst", "analytics", "business intelligence", "tableau", "power bi", "looker", "statistics", "a/b testing", "experimentation", "forecasting", "dashboard", "pandas", "r studio", "etl", "elt", "data pipeline", "data warehouse", "snowflake", "bigquery", "databricks", "dbt", "airflow", "kpi reporting", "sql"],
        "job_families": ["Data Analysis & BI", "Data Science & Machine Learning", "Analytics Engineering", "Data Engineering & Platform", "Analytics Leadership"],
        "job_titles": ["Data Analyst", "Business Intelligence Analyst", "Data Scientist", "Analytics Engineer", "BI Developer", "Data Engineer", "Product Analyst", "Analytics Manager"],
        "required_skills": ["Data Analysis", "SQL", "Statistical Analysis", "Data Visualization", "Excel & Spreadsheets", "Stakeholder Communication", "Business Intelligence"],
        "preferred_skills": ["Python", "Reporting & Dashboards", "Data Engineering", "Machine Learning", "Data Science", "Product Analytics", "Big Data Engineering", "Cloud Computing", "Technical Documentation"],
        "tools": ["SQL", "Python (pandas, NumPy, scikit-learn)", "R", "Tableau", "Power BI", "Looker", "Excel / Google Sheets", "dbt", "Airflow", "Snowflake / BigQuery / Databricks"],
        "certifications": [
            {"name": "Google Data Analytics Professional Certificate", "issuer": "Google / Coursera", "why": "Accessible entry credential covering the analytics workflow.", "level": "Foundational"},
            {"name": "Microsoft Certified: Power BI Data Analyst Associate (PL-300)", "issuer": "Microsoft", "why": "Strong BI credential for Power BI-heavy employers.", "level": "Associate"},
            {"name": "AWS Certified Data Engineer – Associate", "issuer": "Amazon Web Services", "why": "Validates cloud data pipeline skills.", "level": "Associate"},
            {"name": "SnowPro Core Certification", "issuer": "Snowflake", "why": "Recognized credential for Snowflake-based analytics teams.", "level": "Associate"},
            {"name": "Databricks Certified Data Analyst Associate", "issuer": "Databricks", "why": "Demonstrates SQL and dashboarding on the Databricks platform.", "level": "Associate"},
        ],
        "experience_expectations": {
            "summary": "Data analyst roles typically expect SQL fluency, a visualization tool and evidence of influencing decisions; data science roles usually expect stronger statistics/Python and a portfolio. Domain knowledge from your current industry is a real advantage for analytics roles.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "A portfolio of 2–3 end-to-end analyses with clear recommendations is a common differentiator.",
                "Analytics engineering (SQL + dbt + data modeling) is a fast-growing hybrid role.",
                "Data engineers typically need stronger software engineering, cloud and pipeline orchestration skills.",
            ],
        },
        "emerging_technologies": [
            "AI-assisted analytics and natural-language BI",
            "Analytics engineering with dbt and semantic layers",
            "Decision intelligence and causal inference",
            "Real-time streaming analytics",
            "Data quality, lineage and observability tooling",
            "Privacy-preserving analytics and clean rooms",
        ],
        "career_paths": [
            {"from": "Domain expert (finance, healthcare, operations, marketing)", "to": "Data / Business Analyst", "typical_years": "0–1 years with upskilling", "notes": "Add SQL, visualization and a portfolio of analyses in your domain."},
            {"from": "Data Analyst", "to": "Senior Analyst → Analytics Manager", "typical_years": "2–4 years per step", "notes": "Grow from reporting to influencing strategy and mentoring."},
            {"from": "Data Analyst", "to": "Data Scientist", "typical_years": "1–3 years", "notes": "Strengthen statistics, Python/ML and experimentation."},
            {"from": "Analyst / BI Developer", "to": "Analytics Engineer → Data Platform Lead", "typical_years": "1–3 years", "notes": "Add dbt, data modeling, Git and software engineering practices."},
        ],
        "adjacent_industries": ["artificial_intelligence", "finance", "marketing_digital", "healthcare"],
        "roles": [
            {"title": "Data Analyst", "level": "entry", "description": "Answers business questions with SQL, spreadsheets, dashboards and clear recommendations.",
             "required_skills": ["Data Analysis", "SQL", "Excel & Spreadsheets", "Reporting & Dashboards", "Data Visualization", "Stakeholder Communication"],
             "preferred_skills": ["Python", "Statistical Analysis", "Business Intelligence", "Data Engineering", "Product Analytics", "Technical Documentation"],
             "certifications": ["Google Data Analytics Professional Certificate", "Microsoft Certified: Power BI Data Analyst Associate (PL-300)"]},
            {"title": "Data Scientist", "level": "mid", "description": "Builds statistical and machine-learning models to forecast, classify and explain outcomes.",
             "required_skills": ["Data Science", "Machine Learning", "Statistical Analysis", "Python", "SQL", "Data Analysis", "Stakeholder Communication"],
             "preferred_skills": ["Deep Learning", "Generative AI & LLMs", "Data Visualization", "Data Engineering", "Cloud Computing", "Technical Documentation"],
             "certifications": ["Google Data Analytics Professional Certificate", "Databricks Certified Data Analyst Associate"]},
            {"title": "Analytics Engineer", "level": "mid", "description": "Models transformed data in the warehouse with version control, tests and documentation.",
             "required_skills": ["SQL", "Data Engineering", "Data Analysis", "Git & Version Control", "Business Intelligence", "Technical Documentation", "Troubleshooting"],
             "preferred_skills": ["Big Data Engineering", "Cloud Computing", "Python", "Data Visualization", "Stakeholder Communication"],
             "certifications": ["SnowPro Core Certification", "AWS Certified Data Engineer – Associate"]},
            {"title": "BI Developer / Dashboard Specialist", "level": "mid", "description": "Designs reliable dashboards and semantic models that support decision-making.",
             "required_skills": ["Business Intelligence", "Reporting & Dashboards", "SQL", "Data Visualization", "Data Analysis", "Stakeholder Communication", "Technical Documentation"],
             "preferred_skills": ["Data Engineering", "Excel & Spreadsheets", "Python", "Product Analytics", "Statistical Analysis"],
             "certifications": ["Microsoft Certified: Power BI Data Analyst Associate (PL-300)"]},
            {"title": "Data Engineer", "level": "mid", "description": "Builds and operates pipelines, warehouses and data quality checks that analysts rely on.",
             "required_skills": ["Data Engineering", "SQL", "Python", "Big Data Engineering", "Cloud Computing", "Troubleshooting", "CI/CD"],
             "preferred_skills": ["Software Development", "Data Analysis", "Linux", "Kubernetes & Containers", "Technical Documentation", "Statistical Analysis"],
             "certifications": ["AWS Certified Data Engineer – Associate", "SnowPro Core Certification"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "product_management",
        "name": "Product Management",
        "blurb": "Product discovery, roadmaps, analytics and AI-native product development.",
        "summary": "Decide what to build and why — by combining customer discovery, data, business judgment and delivery leadership. Product roles increasingly expect fluency with AI capabilities, experimentation and outcome-based roadmaps; transitions from engineering, design, analytics and domain roles are common.",
        "keywords": ["product manager", "product owner", "product management", "product roadmap", "roadmap", "prd", "product strategy", "product discovery", "user research", "go-to-market", "agile", "backlog", "stakeholder", "okr", "a/b testing", "product analytics", "ux", "feature prioritization", "product analyst", "growth"],
        "job_families": ["Core Product Management", "Technical / Platform Product", "Product Operations & Ownership", "Product Analytics & Growth"],
        "job_titles": ["Associate Product Manager", "Product Manager", "Senior Product Manager", "Technical Product Manager", "Product Owner", "Product Analyst", "Growth Product Manager", "Group Product Manager", "Director of Product"],
        "required_skills": ["Product Management", "Stakeholder Communication", "Agile & Scrum", "Business Analysis", "Data Analysis", "Technical Documentation", "Project Management"],
        "preferred_skills": ["Product Analytics", "UX Design & Research", "Strategic Planning", "SQL", "Generative AI & LLMs", "Prompt Engineering", "Marketing Analytics", "Change Management", "Team Leadership"],
        "tools": ["Jira", "Confluence", "Figma", "Amplitude / Mixpanel", "SQL", "Productboard / Aha!", "Miro", "Looker / Tableau", "Notion"],
        "certifications": [
            {"name": "Certified Scrum Product Owner (CSPO)", "issuer": "Scrum Alliance", "why": "Common baseline for Agile product roles.", "level": "Foundation"},
            {"name": "Pragmatic Institute Product Certification", "issuer": "Pragmatic Institute", "why": "Practical product management and marketing foundations.", "level": "Professional"},
            {"name": "AIPMM Certified Product Manager (CPM)", "issuer": "AIPMM", "why": "Vendor-neutral product management credential.", "level": "Professional"},
            {"name": "SAFe Product Owner/Product Manager (POPM)", "issuer": "Scaled Agile", "why": "Useful for product roles in large enterprise/Agile-at-scale environments.", "level": "Foundation"},
            {"name": "AWS Certified AI Practitioner", "issuer": "Amazon Web Services", "why": "Adds AI literacy signal for AI-adjacent product roles.", "level": "Foundational"},
        ],
        "experience_expectations": {
            "summary": "Product roles rarely hire on credentials alone: employers look for evidence of discovery, prioritization and measurable outcomes. Career changers typically transition via adjacent roles (engineering, analytics, design, operations, consulting) and internal moves; an APM role or product-adjacent scope is a common entry point.",
            "typical_years": {"entry": "0–2 years (often via adjacent role)", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Prepare outcome-focused stories: the problem, the evidence, your trade-offs and the measured result.",
                "AI product roles expect literacy in model capabilities, evaluation and limitations — not necessarily coding.",
                "A portfolio of PRDs, discovery notes or case studies can offset a non-traditional background.",
            ],
        },
        "emerging_technologies": [
            "AI-native product discovery and rapid prototyping",
            "Outcome-based roadmaps and continuous discovery habits",
            "Product-led growth and self-serve onboarding",
            "Responsible AI practices, evaluation and model governance",
            "Usage-based pricing and embedded analytics",
            "Experimentation platforms and causal measurement",
        ],
        "career_paths": [
            {"from": "Engineer / Designer / Analyst", "to": "Associate or Product Manager", "typical_years": "1–3 years", "notes": "Take product-adjacent scope, run discovery and own outcomes."},
            {"from": "Product Owner", "to": "Product Manager → Senior PM", "typical_years": "1–3 years per step", "notes": "Shift from backlog execution to discovery, strategy and outcomes."},
            {"from": "Product Manager", "to": "Group PM → Director / Head of Product", "typical_years": "2–4 years per step", "notes": "Lead portfolios, PMs and cross-functional strategy."},
            {"from": "Domain expert", "to": "Technical / AI Product Manager", "typical_years": "1–2 years", "notes": "Combine domain depth with AI literacy and delivery evidence."},
        ],
        "adjacent_industries": ["software_it", "artificial_intelligence", "data_science", "marketing_digital"],
        "roles": [
            {"title": "Product Manager", "level": "mid", "description": "Owns a product area end to end: discovery, prioritization, delivery and outcomes.",
             "required_skills": ["Product Management", "Stakeholder Communication", "Agile & Scrum", "Business Analysis", "Data Analysis", "Product Analytics", "Technical Documentation"],
             "preferred_skills": ["UX Design & Research", "Strategic Planning", "SQL", "Project Management", "Change Management", "Generative AI & LLMs"],
             "certifications": ["Certified Scrum Product Owner (CSPO)", "Pragmatic Institute Product Certification"]},
            {"title": "Technical Product Manager (AI / Platform)", "level": "senior", "description": "Shapes technical or AI-powered products, balancing feasibility, evaluation and user value.",
             "required_skills": ["Product Management", "Technical Documentation", "Stakeholder Communication", "Agile & Scrum", "Software Development", "Generative AI & LLMs", "Data Analysis"],
             "preferred_skills": ["Software Architecture", "Machine Learning", "MLOps", "Cloud Computing", "Product Analytics", "Prompt Engineering"],
             "certifications": ["Certified Scrum Product Owner (CSPO)", "AWS Certified AI Practitioner"]},
            {"title": "Product Owner", "level": "mid", "description": "Maximizes delivery value by managing the backlog, requirements and stakeholder alignment.",
             "required_skills": ["Agile & Scrum", "Requirements Management", "Stakeholder Communication", "Business Analysis", "Product Management"],
             "preferred_skills": ["Technical Documentation", "Data Analysis", "Project Management", "UX Design & Research", "Test Management"],
             "certifications": ["Certified Scrum Product Owner (CSPO)", "SAFe Product Owner/Product Manager (POPM)"]},
            {"title": "Product Analyst", "level": "entry", "description": "Measures product usage and experiments to inform prioritization and growth decisions.",
             "required_skills": ["Product Analytics", "Data Analysis", "SQL", "Reporting & Dashboards", "Stakeholder Communication", "Product Management"],
             "preferred_skills": ["Statistical Analysis", "Python", "UX Design & Research", "Data Visualization", "Technical Documentation"],
             "certifications": ["Google Data Analytics Professional Certificate"]},
            {"title": "Growth Product Manager", "level": "mid", "description": "Owns acquisition, activation and retention experiments across the funnel.",
             "required_skills": ["Product Management", "Product Analytics", "Digital Marketing", "UX Design & Research", "Data Analysis", "Stakeholder Communication"],
             "preferred_skills": ["Marketing Analytics", "Strategic Planning", "SQL", "Agile & Scrum", "Business Analysis"],
             "certifications": ["Certified Scrum Product Owner (CSPO)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "marketing_digital",
        "name": "Marketing & Digital",
        "blurb": "Digital marketing, content, growth, marketing analytics and operations.",
        "summary": "Grow awareness, demand and retention through digital channels, content and analytics. Employers expect channel fluency, measurement discipline and AI-assisted content workflows; analytics and operations roles are increasingly data-heavy.",
        "keywords": ["marketing", "seo", "sem", "campaign", "content marketing", "social media", "brand", "email marketing", "hubspot", "google analytics", "google ads", "salesforce marketing", "copywriting", "ppc", "demand generation", "leads", "crm", "marketing manager", "digital marketing", "communications", "public relations", "event marketing", "growth marketing"],
        "job_families": ["Digital Marketing & Growth", "Content & Brand", "Marketing Analytics & Operations", "Demand Generation & Events"],
        "job_titles": ["Digital Marketing Specialist", "Marketing Manager", "Content Strategist", "Growth Marketer", "Marketing Analyst", "Marketing Operations Manager", "Demand Generation Manager", "Social Media Manager", "Communications Specialist"],
        "required_skills": ["Digital Marketing", "Marketing Analytics", "Data Analysis", "Stakeholder Communication", "Project Management", "Excel & Spreadsheets", "Budgeting & Forecasting"],
        "preferred_skills": ["Product Analytics", "UX Design & Research", "CRM Administration", "Sales & Business Development", "Event Marketing", "Strategic Planning", "Reporting & Dashboards", "SQL", "Generative AI & LLMs", "Team Leadership"],
        "tools": ["Google Analytics 4", "Google Ads", "Meta Ads Manager", "HubSpot", "Salesforce Marketing Cloud", "SEMrush / Ahrefs", "Mailchimp / Klaviyo", "Looker Studio", "Canva", "WordPress"],
        "certifications": [
            {"name": "Google Analytics Certification (GA4)", "issuer": "Google Skillshop", "why": "Baseline measurement credential for digital marketing roles.", "level": "Entry"},
            {"name": "Google Ads Search Certification", "issuer": "Google Skillshop", "why": "Widely expected for paid search roles.", "level": "Entry"},
            {"name": "HubSpot Inbound Marketing Certification", "issuer": "HubSpot Academy", "why": "Covers inbound methodology and lifecycle marketing.", "level": "Foundation"},
            {"name": "Meta Certified Digital Marketing Associate", "issuer": "Meta", "why": "Useful for paid social and social media roles.", "level": "Entry"},
            {"name": "Salesforce Certified Administrator", "issuer": "Salesforce", "why": "Valuable for marketing operations and CRM-heavy roles.", "level": "Associate"},
        ],
        "experience_expectations": {
            "summary": "Specialist roles usually expect 1–3 years or a strong portfolio of campaigns/content; managers typically need 5+ years with budget and channel ownership. Measurable outcomes (conversion, pipeline, ROAS, retention, engagement) outweigh tool lists.",
            "typical_years": {"entry": "0–2 years", "mid": "2–5 years", "senior": "5–8 years", "lead": "8+ years"},
            "notes": [
                "Portfolios showing campaign strategy, creative samples and measured results are highly effective.",
                "Analytics fluency (GA4, dashboards, SQL basics) separates strong candidates.",
                "AI content tools are expected for drafting, but editorial judgment and brand governance remain human skills.",
            ],
        },
        "emerging_technologies": [
            "Generative AI content workflows with brand guardrails",
            "First-party data and privacy-safe measurement",
            "AI search optimization (answer engines)",
            "Lifecycle automation and personalization",
            "Retail media networks",
            "Creator partnerships and community-led growth",
        ],
        "career_paths": [
            {"from": "Marketing Coordinator / Specialist", "to": "Marketing Manager → Head of Marketing", "typical_years": "2–4 years per step", "notes": "Add budget ownership, channel strategy and team leadership."},
            {"from": "Content Writer / Specialist", "to": "Content Strategist → Content Lead", "typical_years": "2–3 years", "notes": "Move from producing content to planning, measurement and governance."},
            {"from": "Digital Marketer", "to": "Growth / Performance Marketing Manager", "typical_years": "2–4 years", "notes": "Own funnel metrics, experimentation and media budgets."},
            {"from": "Marketing Analyst / Coordinator", "to": "Marketing Operations / Analytics Lead", "typical_years": "2–4 years", "notes": "Build CRM, automation, data and reporting depth."},
        ],
        "adjacent_industries": ["product_management", "data_science", "software_it"],
        "roles": [
            {"title": "Digital Marketing Specialist", "level": "entry", "description": "Executes organic and paid campaigns across search, social, email and content.",
             "required_skills": ["Digital Marketing", "Marketing Analytics", "Data Analysis", "Stakeholder Communication", "Excel & Spreadsheets"],
             "preferred_skills": ["CRM Administration", "UX Design & Research", "Reporting & Dashboards", "Project Management", "Event Marketing"],
             "certifications": ["Google Analytics Certification (GA4)", "Google Ads Search Certification"]},
            {"title": "Marketing Manager", "level": "mid", "description": "Owns marketing plans, budgets, agencies and cross-channel results.",
             "required_skills": ["Digital Marketing", "Marketing Analytics", "Project Management", "Budgeting & Forecasting", "Stakeholder Communication", "Team Leadership", "Data Analysis"],
             "preferred_skills": ["Strategic Planning", "Vendor & Supplier Management", "CRM Administration", "Event Marketing", "Change Management", "Sales & Business Development"],
             "certifications": ["HubSpot Inbound Marketing Certification", "Google Analytics Certification (GA4)"]},
            {"title": "Content Strategist", "level": "mid", "description": "Plans and governs content that attracts, educates and converts the target audience.",
             "required_skills": ["Digital Marketing", "Stakeholder Communication", "Technical Documentation", "Data Analysis", "Project Management"],
             "preferred_skills": ["UX Design & Research", "Marketing Analytics", "Generative AI & LLMs", "Prompt Engineering", "Event Marketing"],
             "certifications": ["HubSpot Inbound Marketing Certification"]},
            {"title": "Marketing Analytics / Operations Analyst", "level": "mid", "description": "Owns measurement, CRM data quality, automation and reporting for marketing.",
             "required_skills": ["Marketing Analytics", "Data Analysis", "SQL", "Reporting & Dashboards", "Excel & Spreadsheets", "CRM Administration", "Stakeholder Communication"],
             "preferred_skills": ["Digital Marketing", "Product Analytics", "Statistical Analysis", "Data Visualization", "Data Engineering"],
             "certifications": ["Google Analytics Certification (GA4)", "Salesforce Certified Administrator"]},
            {"title": "Growth Marketer", "level": "mid", "description": "Runs funnel experiments across acquisition, activation and retention.",
             "required_skills": ["Digital Marketing", "Marketing Analytics", "Product Analytics", "Data Analysis", "UX Design & Research", "Project Management"],
             "preferred_skills": ["Statistical Analysis", "SQL", "Generative AI & LLMs", "Budgeting & Forecasting", "Stakeholder Communication"],
             "certifications": ["Google Ads Search Certification", "Google Analytics Certification (GA4)"]},
        ],
    },
    # ------------------------------------------------------------------ #
    {
        "id": "education",
        "name": "Education",
        "blurb": "Teaching, curriculum and instructional design, coaching, edtech and education program management.",
        "summary": "Help people learn — as a classroom teacher, instructional designer, coach, edtech specialist or education program manager. Public K-12 roles require state licensure; learning design, training and edtech roles increasingly value AI literacy, learning analytics and digital production skills.",
        "keywords": ["teacher", "teaching", "classroom", "curriculum", "lesson plan", "student", "students", "school", "district", "k-12", "elementary", "secondary", "instruction", "iep", "student assessment", "principal", "educator", "tutoring", "learning", "edtech", "canvas", "blackboard", "google classroom", "instructional design", "pedagogy"],
        "job_families": ["K-12 Teaching", "Instructional Design & Learning Experience", "Instructional Coaching & Teacher Leadership", "Education Program Management", "EdTech Training & Support"],
        "job_titles": ["K-12 Teacher", "Instructional Designer", "Instructional Coach", "Curriculum Specialist", "Education Program Manager", "EdTech Trainer", "Learning Experience Designer", "Assistant Principal"],
        "required_skills": ["Classroom Instruction", "Curriculum Design", "Student Assessment", "Classroom Technology", "Student & Family Communication", "Stakeholder Communication"],
        "preferred_skills": ["Instructional Design", "Training & Mentoring", "Data Analysis", "Technical Documentation", "Learning & Development", "Project Management", "Team Leadership", "Change Management", "Generative AI & LLMs", "Prompt Engineering"],
        "tools": ["Google Classroom", "Canvas LMS", "Blackboard", "PowerSchool / Infinite Campus", "Nearpod", "Kahoot!", "Microsoft Teams", "Zoom", "Seesaw", "Excel"],
        "certifications": [
            {"name": "State Teaching License / Certification", "issuer": "State education agency", "why": "Required for public K-12 teaching roles; requirements vary by state.", "level": "Required for K-12"},
            {"name": "Google Certified Educator Level 1 & 2", "issuer": "Google for Education", "why": "Practical edtech integration credential for teachers and trainers.", "level": "Entry"},
            {"name": "Microsoft Certified Educator (MCE)", "issuer": "Microsoft", "why": "Demonstrates technology-supported learning design.", "level": "Entry"},
            {"name": "ISTE Certified Educator", "issuer": "ISTE", "why": "Recognized signal for technology-integrated teaching and coaching.", "level": "Professional"},
            {"name": "ATD Instructional Design Certificate", "issuer": "Association for Talent Development", "why": "Practical credential for instructional design roles.", "level": "Professional"},
            {"name": "Project Management Professional (PMP)", "issuer": "Project Management Institute", "why": "Useful for education program management roles.", "level": "Professional"},
        ],
        "experience_expectations": {
            "summary": "K-12 districts typically require a teaching license and student-teaching or supervised classroom experience; instructional design and training roles value portfolio artifacts (courses, curricula, assessments) more than specific degrees. Teacher leadership and coaching roles usually expect 3–5 years of classroom experience.",
            "typical_years": {"entry": "0–1 years (with licensure)", "mid": "2–5 years", "senior": "5–10 years", "lead": "10+ years"},
            "notes": [
                "For instructional design, build a portfolio showing needs analysis, learning objectives, assessments and evaluation.",
                "Learning management systems (Canvas, Google Classroom) and basic data literacy are expected beyond the classroom.",
                "AI literacy for lesson design and responsible use is becoming a hiring differentiator.",
            ],
        },
        "emerging_technologies": [
            "Generative AI for lesson design and feedback (with responsible-use policies)",
            "Blended and personalized learning platforms",
            "Learning analytics and early-warning systems",
            "Micro-credentials and competency-based learning",
            "VR/AR for immersive instruction",
            "Student data privacy and cybersecurity for schools",
        ],
        "career_paths": [
            {"from": "Classroom Teacher", "to": "Mentor / Team Lead Teacher → Instructional Coach → Assistant Principal", "typical_years": "2–5 years per step", "notes": "Build coaching, data and adult-learning skills plus leadership credentials."},
            {"from": "Classroom Teacher", "to": "Instructional Designer / Learning Experience Designer", "typical_years": "1–3 years", "notes": "Create a portfolio using ADDIE/SAM, storyboards and LMS builds."},
            {"from": "Teacher / Trainer", "to": "EdTech Trainer or Customer Success in EdTech", "typical_years": "1–3 years", "notes": "Combine classroom credibility with product training and change management."},
            {"from": "Teacher Leader / Coordinator", "to": "Education Program Manager", "typical_years": "2–4 years", "notes": "Add budgeting, grant/program operations and stakeholder management."},
        ],
        "adjacent_industries": ["healthcare", "product_management", "data_science"],
        "roles": [
            {"title": "K-12 Teacher", "level": "mid", "description": "Plans and delivers instruction, assesses learning and partners with families.",
             "required_skills": ["Classroom Instruction", "Curriculum Design", "Student Assessment", "Classroom Technology", "Student & Family Communication"],
             "preferred_skills": ["Instructional Design", "Training & Mentoring", "Team Leadership", "Data Analysis", "Technical Documentation"],
             "certifications": ["State Teaching License / Certification", "Google Certified Educator Level 1 & 2"]},
            {"title": "Instructional Designer", "level": "mid", "description": "Designs learning experiences and curricula for schools, universities or corporate training.",
             "required_skills": ["Instructional Design", "Curriculum Design", "Learning & Development", "Technical Documentation", "Project Management", "Classroom Technology", "Stakeholder Communication"],
             "preferred_skills": ["Generative AI & LLMs", "UX Design & Research", "Data Analysis", "Training & Mentoring", "Prompt Engineering"],
             "certifications": ["ATD Instructional Design Certificate", "ISTE Certified Educator"]},
            {"title": "Instructional Coach / Teacher Leader", "level": "senior", "description": "Coaches teachers to improve instruction through observation, feedback and professional learning.",
             "required_skills": ["Training & Mentoring", "Classroom Instruction", "Curriculum Design", "Student Assessment", "Stakeholder Communication", "Team Leadership"],
             "preferred_skills": ["Instructional Design", "Learning & Development", "Change Management", "Data Analysis", "Project Management"],
             "certifications": ["ISTE Certified Educator", "State Teaching License / Certification"]},
            {"title": "Education Program Manager", "level": "senior", "description": "Runs grants, programs or district initiatives with budgets, partners and measurable outcomes.",
             "required_skills": ["Program Management", "Stakeholder Communication", "Budgeting & Forecasting", "Project Management", "Data Analysis", "Technical Documentation", "Team Leadership"],
             "preferred_skills": ["Change Management", "Learning & Development", "Training & Mentoring", "Vendor & Supplier Management", "Risk Management"],
             "certifications": ["Project Management Professional (PMP)"]},
            {"title": "EdTech Trainer / Learning Experience Designer", "level": "mid", "description": "Trains educators on digital tools and designs engaging blended learning experiences.",
             "required_skills": ["Instructional Design", "Classroom Technology", "Training & Mentoring", "Curriculum Design", "Stakeholder Communication", "Project Management"],
             "preferred_skills": ["UX Design & Research", "Generative AI & LLMs", "Technical Documentation", "Data Analysis", "Change Management"],
             "certifications": ["Google Certified Educator Level 1 & 2", "Microsoft Certified Educator (MCE)"]},
        ],
    },
]


def _validate_catalog() -> None:
    ids: set[str] = set()
    for ind in INDUSTRIES:
        assert ind["id"] not in ids, f"duplicate industry id {ind['id']}"
        ids.add(ind["id"])
        for key in ("required_skills", "preferred_skills"):
            for skill in ind.get(key, []):
                assert skill in SKILLS, f"{ind['id']}.{key}: unknown skill '{skill}'"
        for role in ind.get("roles", []):
            for key in ("required_skills", "preferred_skills"):
                for skill in role.get(key, []):
                    assert skill in SKILLS, f"{ind['id']} role {role['title']}.{key}: unknown skill '{skill}'"
    for ind in INDUSTRIES:
        for adj in ind.get("adjacent_industries", []):
            assert adj in ids, f"{ind['id']}: unknown adjacent industry '{adj}'"


_validate_catalog()
INDUSTRIES_BY_ID: dict[str, dict[str, Any]] = {ind["id"]: ind for ind in INDUSTRIES}


def list_industries() -> list[dict[str, Any]]:
    return INDUSTRIES


def get_industry(industry_id: str) -> dict[str, Any] | None:
    return INDUSTRIES_BY_ID.get((industry_id or "").strip().lower())


def industry_exists(industry_id: str) -> bool:
    return (industry_id or "").strip().lower() in INDUSTRIES_BY_ID


def industry_name(industry_id: str) -> str:
    ind = get_industry(industry_id)
    return ind["name"] if ind else (industry_id or "").replace("_", " ").title()


def find_industry_by_name(name: str) -> dict[str, Any] | None:
    low = (name or "").strip().lower()
    if not low:
        return None
    if low in INDUSTRIES_BY_ID:
        return INDUSTRIES_BY_ID[low]
    for ind in INDUSTRIES:
        if low == ind["name"].lower() or low == ind["name"].lower().replace(" & ", " and "):
            return ind
    for ind in INDUSTRIES:
        if low in ind["name"].lower() or ind["name"].lower() in low:
            return ind
    # alias matching
    aliases = {
        "tech": "software_it", "technology": "software_it", "it": "software_it", "software": "software_it",
        "ai": "artificial_intelligence", "ml": "artificial_intelligence",
        "health": "healthcare", "nursing": "healthcare", "medical": "healthcare",
        "accounting": "finance", "banking": "finance", "financial services": "finance",
        "operations": "manufacturing", "production": "manufacturing", "logistics": "manufacturing",
        "defense": "aerospace", "aviation": "aerospace", "space": "aerospace",
        "cyber": "cybersecurity", "information security": "cybersecurity", "infosec": "cybersecurity",
        "data": "data_science", "analytics": "data_science", "data analytics": "data_science",
        "product": "product_management", "marketing": "marketing_digital", "digital marketing": "marketing_digital",
        "teaching": "education", "k-12": "education", "higher education": "education",
    }
    target = aliases.get(low)
    return INDUSTRIES_BY_ID.get(target) if target else None


def find_role(industry: dict[str, Any], role_title: str | None) -> dict[str, Any] | None:
    if not role_title:
        return None
    low = role_title.strip().lower()
    roles = industry.get("roles", [])
    for role in roles:
        if role["title"].lower() == low:
            return role
    for role in roles:
        if low in role["title"].lower() or role["title"].lower() in low:
            return role
    return None


def detect_industries(text: str, limit: int = 3) -> list[dict[str, Any]]:
    """Detect likely industries from resume/job text via weighted keyword hits."""
    low = " " + " ".join((text or "").lower().split()) + " "
    results: list[dict[str, Any]] = []
    for ind in INDUSTRIES:
        score = 0
        matched: list[str] = []
        for kw in ind.get("keywords", []):
            if not kw:
                continue
            k = kw.lower()
            # word-boundary-ish match for short keywords, substring for longer ones
            if len(k) <= 4 and k.isalpha():
                hit = f" {k} " in low or f" {k}," in low or f" {k}." in low or f" {k}/" in low
            else:
                hit = k in low
            if hit:
                score += 1
                matched.append(kw)
        if score:
            results.append({"id": ind["id"], "name": ind["name"], "score": score, "matched_keywords": matched[:8]})
    results.sort(key=lambda r: -r["score"])
    return results[:limit]


def target_profile(industry_id: str, role_title: str | None = None) -> dict[str, Any] | None:
    """Return required/preferred skills, certifications and tools for a target."""
    ind = get_industry(industry_id)
    if not ind:
        return None
    role = find_role(ind, role_title)
    if role:
        required = list(dict.fromkeys(role.get("required_skills", []) + ind.get("required_skills", [])))
        preferred = [s for s in dict.fromkeys(role.get("preferred_skills", []) + ind.get("preferred_skills", [])) if s not in required]
        cert_names = list(dict.fromkeys(role.get("certifications", []) + [c["name"] for c in ind.get("certifications", [])]))
        role_title_resolved = role["title"]
        role_description = role.get("description")
        role_level = role.get("level")
    else:
        required = list(ind.get("required_skills", []))
        preferred = [s for s in ind.get("preferred_skills", []) if s not in required]
        cert_names = [c["name"] for c in ind.get("certifications", [])]
        role_title_resolved = role_title or None
        role_description = None
        role_level = None
    cert_lookup = {c["name"]: c for c in ind.get("certifications", [])}
    certifications = []
    for name in cert_names:
        base = cert_lookup.get(name)
        if base:
            certifications.append(base)
        else:
            # role-specific certification; find issuer hint from the catalog entry with matching name
            certifications.append({"name": name, "issuer": "Industry certifying body", "why": "Role-relevant credential recommended in the Futurionyx catalog. Verify current requirements with the issuer.", "level": "Role-specific"})
    return {
        "industry": ind,
        "role": role,
        "role_title": role_title_resolved,
        "role_description": role_description,
        "role_level": role_level,
        "required_skills": required,
        "preferred_skills": preferred,
        "certifications": certifications,
        "tools": ind.get("tools", []),
    }
