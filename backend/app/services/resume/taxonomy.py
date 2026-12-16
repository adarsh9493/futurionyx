"""Industry-independent skills taxonomy.

This module is domain knowledge, not user data. It powers skill detection in
resumes and job descriptions, transferable-skill bridges, gap analysis, and
learning suggestions. It deliberately spans many industries so Futurionyx never
assumes a technology or automotive background.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SkillDef:
    name: str
    family: str
    aliases: tuple[str, ...]
    kind: str = "skill"  # skill | tool | technology
    related: tuple[str, ...] = ()
    category: str = ""


FAMILY_LABELS: dict[str, str] = {
    "validation_testing": "Validation & Testing",
    "systems_engineering": "Systems & Integration Engineering",
    "embedded_systems": "Embedded & Automotive Systems",
    "automotive": "Automotive Systems",
    "software_development": "Software Development",
    "cloud_devops": "Cloud & DevOps",
    "data_analysis": "Data & Analytics",
    "data_engineering": "Data Engineering",
    "ai_ml": "AI & Machine Learning",
    "cybersecurity": "Cybersecurity",
    "quality_compliance": "Quality & Compliance",
    "project_leadership": "Project & Program Leadership",
    "communication": "Communication & Documentation",
    "operations_improvement": "Process & Operations Improvement",
    "manufacturing": "Manufacturing & Production",
    "supply_chain": "Supply Chain & Procurement",
    "engineering_design": "Engineering Design",
    "aerospace": "Aerospace Engineering",
    "finance_accounting": "Finance & Accounting",
    "healthcare_clinical": "Clinical Care",
    "healthcare_ops": "Healthcare Operations",
    "marketing": "Marketing & Growth",
    "product": "Product Management",
    "design_ux": "UX & Design",
    "sales": "Sales & Customer Growth",
    "customer": "Customer Service",
    "hr": "People Operations & Recruiting",
    "education": "Teaching & Learning",
    "business_analysis": "Business Analysis & Strategy",
    "problem_solving": "Problem Solving",
    "governance": "Risk & Governance",
}

_SKILL_LIST: list[SkillDef] = [
    # ------------------------------------------------------------------ #
    # Cross-industry transferable skills
    # ------------------------------------------------------------------ #
    SkillDef("Root Cause Analysis", "problem_solving",
             (r"root[\s-]cause analysis", r"\brca\b", r"root[\s-]cause", r"5[\s-]whys?", r"fishbone", r"fault tree"),
             related=("Defect Triage", "Troubleshooting", "Quality Assurance", "Process Improvement", "Data Analysis", "Failure Analysis")),
    SkillDef("Defect Triage", "problem_solving",
             (r"defect triage", r"bug triage", r"issue triage", r"triage defects?", r"triage (?:issues|bugs)"),
             related=("Root Cause Analysis", "Software Testing", "Quality Assurance")),
    SkillDef("Troubleshooting", "problem_solving",
             (r"troubleshoot\w*", r"debugg\w*", r"diagnos(?:e|ed|ing|is|tic)\w*", r"fault isolation", r"reproduc(?:e|ed|ing) (?:failures?|issues?|defects?)", r"resolve[ds]? (?:complex )?(?:issues?|defects?|failures?)"),
             related=("Root Cause Analysis", "Defect Triage", "Hardware-Software Integration", "Incident Response", "Equipment Maintenance")),
    SkillDef("Incident Response", "problem_solving",
             (r"incident response", r"incident management", r"production issues?", r"outages?", r"postmortems?", r"on[\s-]call"),
             related=("Root Cause Analysis", "Troubleshooting", "Cloud Operations", "Cybersecurity")),
    SkillDef("Process Improvement", "operations_improvement",
             (r"process improvement\w*", r"continuous improvement", r"\bkaizen\b", r"streamlin(?:e|ed|ing)", r"efficien(?:cy|cies) improvement", r"reduc(?:e|ed|ing) (?:manual|repetitive|cycle|processing) (?:effort|time|steps|work)"),
             related=("Lean Six Sigma", "Quality Assurance", "Project Management", "Operations Management", "Change Management", "Automation")),
    SkillDef("Lean Six Sigma", "operations_improvement",
             (r"six sigma", r"lean manufacturing", r"lean six sigma", r"\b5s\b", r"value stream mapping", r"\bdmaic\b", r"lean principles", r"lean methodologies?"),
             related=("Process Improvement", "Quality Management", "Manufacturing Operations", "Root Cause Analysis", "Statistical Analysis")),
    SkillDef("Project Management", "project_leadership",
             (r"project management", r"managed (?:multiple )?projects?", r"project planning", r"project delivery", r"project schedules?", r"cross[\s-]functional projects?"),
             related=("Program Management", "Agile & Scrum", "Stakeholder Communication", "Risk Management", "Budgeting & Forecasting", "Change Management")),
    SkillDef("Program Management", "project_leadership",
             (r"program management", r"managed (?:a )?(?:portfolio|program)", r"program delivery", r"portfolio management"),
             related=("Project Management", "Stakeholder Communication", "Risk Management", "Budgeting & Forecasting")),
    SkillDef("Agile & Scrum", "project_leadership",
             (r"\bagile\b", r"\bscrum\b", r"\bkanban\b", r"sprint planning", r"backlog grooming", r"sprint retrospectives?", r"\bsafe agile\b", r"user stories"),
             related=("Project Management", "Product Management", "Software Development", "Business Analysis")),
    SkillDef("Team Leadership", "project_leadership",
             (r"team leadership", r"led (?:a |the |cross[\s-]functional |distributed )?(?:\d+[\s-]*member )?(?:team|teams|engineers|staff|group)", r"leading (?:a )?(?:distributed )?(?:\d+[\s-]*member )?team", r"lead(?:ing)? \w+ (?:engineering )?teams?", r"supervis(?:e|ed|ing|or|ion)", r"managed (?:a )?team of (?:\d+|staff|employees)", r"people manage\w*", r"mentor(?:ed|ing)? (?:junior |new )?(?:engineers|staff|team members|analysts|nurses|teachers|associates)"),
             related=("Stakeholder Communication", "Training & Mentoring", "Project Management", "Change Management")),
    SkillDef("Stakeholder Communication", "communication",
             (r"stakeholders?", r"cross[\s-]functional", r"presented (?:findings|results|status|recommendations|reports?)", r"present(?:ing|s)? .{0,40}(?:leadership|executives|clients|stakeholders|board)", r"executive (?:reports?|presentations?)", r"liaison", r"collaborat(?:e|ed|ing|ion) with .{0,50}(?:teams?|suppliers?|vendors?|partners?|departments?)"),
             related=("Technical Documentation", "Negotiation", "Team Leadership", "Business Analysis", "Customer Service")),
    SkillDef("Technical Documentation", "communication",
             (r"technical documentation", r"technical writing", r"document(?:ed|ing) (?:reusable )?(?:frameworks?|processes|procedures|guidelines|standards|sops?|specifications?)", r"standard operating procedures?", r"\bsops?\b", r"authored .{0,40}(?:documentation|guides?|procedures?|specifications?|reports?)", r"work instructions?"),
             related=("Stakeholder Communication", "Regulatory Compliance", "Quality Management", "Requirements Management")),
    SkillDef("Training & Mentoring", "communication",
             (r"mentor(?:ed|ing|ship)?", r"coach(?:ed|ing)? (?:junior |new )?(?:staff|team|engineers|analysts|nurses|teachers|associates|employees)", r"train(?:ed|ing) (?:new |junior )?(?:staff|team|employees|users|operators|nurses|associates)", r"onboard(?:ed|ing) (?:new )?(?:staff|team|employees|hires)", r"knowledge transfer"),
             related=("Team Leadership", "Learning & Development", "Classroom Instruction", "Stakeholder Communication")),
    SkillDef("Risk Management", "governance",
             (r"risk management", r"risk assessments?", r"risk analysis", r"risk mitigation", r"mitigat(?:e|ed|ing) risks?", r"enterprise risk", r"business continuity"),
             related=("Regulatory Compliance", "Quality Assurance", "Project Management", "Cybersecurity", "Functional Safety")),
    SkillDef("Vendor & Supplier Management", "supply_chain",
             (r"vendor management", r"supplier management", r"supplier collaboration", r"suppliers?", r"vendors?", r"procurement", r"third[\s-]party (?:management|relationships?|vendors?)", r"contract negotiation", r"sourcing", r"oem[\s-]supplier"),
             related=("Supply Chain Management", "Negotiation", "Stakeholder Communication", "Budgeting & Forecasting")),
    SkillDef("Budgeting & Forecasting", "finance_accounting",
             (r"budget(?:s|ing|ed)?", r"forecast(?:s|ing|ed)?", r"p&l", r"variance analysis", r"fp&a", r"cost control", r"capex", r"opex", r"financial modeling", r"financial analysis"),
             related=("Financial Reporting", "Cost Accounting", "Project Management", "Operations Management")),
    SkillDef("Change Management", "project_leadership",
             (r"change management", r"organizational change", r"change adoption", r"transformation initiative", r"adoption plans?"),
             related=("Project Management", "Stakeholder Communication", "Training & Mentoring", "Process Improvement")),
    SkillDef("Negotiation", "sales",
             (r"negotiat(?:e|ed|ing|ion)", r"contract negotiations?"),
             related=("Vendor & Supplier Management", "Sales & Business Development", "Stakeholder Communication")),

    # ------------------------------------------------------------------ #
    # Data & analytics
    # ------------------------------------------------------------------ #
    SkillDef("Data Analysis", "data_analysis",
             (r"data analysis", r"data analytics", r"analy[sz](?:e|ed|ing) (?:large )?(?:data|datasets?|results|metrics|trends|test results?)", r"data[\s-]driven", r"trend analysis", r"root[\s-]cause data", r"kpis?", r"quantitative analysis", r"exploratory data analysis", r"\beda\b"),
             related=("Statistical Analysis", "Reporting & Dashboards", "SQL", "Excel & Spreadsheets", "Data Visualization")),
    SkillDef("Reporting & Dashboards", "data_analysis",
             (r"dashboards?", r"power bi", r"tableau", r"looker", r"kpi reporting", r"reporting (?:packages?|tools?|frameworks?)", r"reporting", r"data visualization", r"executive reporting"),
             related=("Data Analysis", "Data Visualization", "Excel & Spreadsheets", "Stakeholder Communication")),
    SkillDef("Excel & Spreadsheets", "data_analysis",
             (r"excel", r"spreadsheets?", r"google sheets", r"vlookup", r"pivot tables?", r"macros?"),
             kind="tool", related=("Data Analysis", "Reporting & Dashboards", "Financial Reporting", "Statistical Analysis")),
    SkillDef("SQL", "data_engineering",
             (r"\bsql\b", r"mysql", r"postgres(?:ql)?", r"sql server", r"t[\s-]sql", r"pl/sql", r"sqlite", r"bigquery", r"oracle sql"),
             kind="technology", related=("Data Engineering", "Data Analysis", "Database Administration", "Business Intelligence")),
    SkillDef("Data Engineering", "data_engineering",
             (r"\betl\b", r"\belt\b", r"data pipelines?", r"data engineering", r"data warehouses?", r"data lakes?", r"data modeling"),
             related=("SQL", "Cloud Computing", "Data Analysis", "Big Data Engineering", "Database Administration")),
    SkillDef("Big Data Engineering", "data_engineering",
             (r"apache spark", r"\bspark\b", r"\bpyspark\b", r"\bhadoop\b", r"\bkafka\b", r"\bairflow\b", r"\bdbt\b", r"databricks", r"snowflake", r"\bredshift\b"),
             kind="technology", related=("Data Engineering", "SQL", "Cloud Computing", "Python")),
    SkillDef("Database Administration", "data_engineering",
             (r"database administration", r"\bdba\b", r"database tuning", r"backup and recovery", r"indexing", r"query optimization"),
             related=("SQL", "Data Engineering", "Linux")),
    SkillDef("Business Intelligence", "data_analysis",
             (r"business intelligence", r"\bbi\b (?:reporting|dashboards?|tools?)", r"olap", r"data storytelling"),
             related=("Reporting & Dashboards", "SQL", "Data Analysis")),
    SkillDef("Statistical Analysis", "data_analysis",
             (r"statistical analysis", r"statistics", r"hypothesis testing", r"regression analysis", r"a/b tests?", r"ab testing", r"experimental design", r"minitab", r"\bspss\b", r"\bsas\b", r"confidence intervals?"),
             related=("Data Analysis", "Machine Learning", "Product Analytics", "Lean Six Sigma")),
    SkillDef("Data Visualization", "data_analysis",
             (r"data visualization", r"matplotlib", r"seaborn", r"plotly", r"\bd3\.?js\b", r"ggplot", r"chart design"),
             kind="tool", related=("Reporting & Dashboards", "Data Analysis", "Python", "R")),
    SkillDef("Python", "software_development",
             (r"python", r"pandas", r"numpy", r"pytest", r"fastapi", r"django", r"flask"),
             kind="technology", related=("Test Automation", "Data Analysis", "Automation", "Software Development", "Machine Learning", "Scripting")),

    # ------------------------------------------------------------------ #
    # Software, cloud, data science & AI
    # ------------------------------------------------------------------ #
    SkillDef("Software Development", "software_development",
             (r"software development", r"software engineering", r"full[\s-]stack", r"backend development", r"front[\s-]end development", r"web development", r"api development", r"microservices", r"object[\s-]oriented", r"rest(?:ful)? apis?", r"software design"),
             related=("Software Architecture", "Software Testing", "Cloud Computing", "DevOps", "Mobile Development")),
    SkillDef("Software Architecture", "software_development",
             (r"software architecture", r"system design", r"solution architecture", r"technical architecture", r"design patterns", r"distributed systems", r"scalable systems", r"api design"),
             related=("Software Development", "Systems Engineering", "Cloud Computing", "DevOps")),
    SkillDef("JavaScript", "software_development",
             (r"javascript", r"ecmascript", r"jquery"),
             kind="technology", related=("TypeScript", "React", "Node.js", "HTML & CSS", "Software Development")),
    SkillDef("TypeScript", "software_development",
             (r"typescript",),
             kind="technology", related=("JavaScript", "React", "Node.js", "Software Development")),
    SkillDef("React", "software_development",
             (r"\breact(?:\.js|js)?\b", r"react native"),
             kind="technology", related=("JavaScript", "TypeScript", "HTML & CSS", "Frontend Development", "Software Development")),
    SkillDef("Node.js", "software_development",
             (r"node\.?js", r"express\.js"),
             kind="technology", related=("JavaScript", "TypeScript", "REST APIs", "Software Development")),
    SkillDef("REST APIs", "software_development",
             (r"rest(?:ful)? apis?", r"api integrations?", r"graphql", r"grpc"),
             kind="technology", related=("Software Development", "Software Architecture", "Node.js", "Python")),
    SkillDef("Java", "software_development",
             (r"\bjava\b(?!script)", r"spring boot", r"j2ee", r"hibernate"),
             kind="technology", related=("Software Development", "Software Architecture", "SQL", "Cloud Computing")),
    SkillDef("C#/.NET", "software_development",
             (r"c#", r"\.net\b", r"asp\.net", r"entity framework", r"dotnet"),
             kind="technology", related=("Software Development", "Software Architecture", "SQL", "Cloud Computing")),
    SkillDef("C/C++", "software_development",
             (r"c\+\+", r"\bc language\b", r"embedded c\b", r"c programming"),
             kind="technology", related=("Embedded Systems", "Software Development", "Systems Engineering", "Python")),
    SkillDef("Go", "software_development",
             (r"\bgolang\b", r"\bgo programming\b", r"\bgo language\b"),
             kind="technology", related=("Software Development", "Cloud Computing", "DevOps", "Software Architecture")),
    SkillDef("Mobile Development", "software_development",
             (r"ios development", r"android development", r"swift", r"kotlin", r"react native", r"flutter", r"mobile applications?", r"mobile development"),
             kind="technology", related=("Software Development", "React", "Java", "UX Design & Research")),
    SkillDef("HTML & CSS", "software_development",
             (r"html5?", r"\bcss3?\b", r"tailwind", r"responsive design", r"accessibility \(wcag", r"\bwcag\b"),
             kind="technology", related=("JavaScript", "React", "UX Design & Research", "Software Development")),
    SkillDef("Git & Version Control", "software_development",
             (r"\bgit\b", r"github", r"gitlab", r"bitbucket", r"version control"),
             kind="tool", related=("Software Development", "DevOps", "CI/CD")),
    SkillDef("Cloud Computing", "cloud_devops",
             (r"\baws\b", r"amazon web services", r"\bazure\b", r"google cloud", r"\bgcp\b", r"cloud computing", r"cloud infrastructure", r"cloud platforms?", r"\bec2\b", r"\bs3\b", r"serverless", r"cloud migration"),
             kind="technology", related=("DevOps", "Kubernetes & Containers", "Cloud Security", "Cloud Operations", "Data Engineering")),
    SkillDef("Cloud Operations", "cloud_devops",
             (r"cloud operations", r"site reliability", r"\bsre\b", r"infrastructure as code", r"terraform", r"ansible", r"cloudformation", r"observability", r"monitoring and alerting", r"high availability", r"disaster recovery"),
             related=("Cloud Computing", "DevOps", "Incident Response", "Linux", "CI/CD")),
    SkillDef("DevOps", "cloud_devops",
             (r"devops", r"ci/cd", r"ci/cd pipelines?", r"continuous integration", r"continuous delivery", r"continuous deployment", r"jenkins", r"github actions", r"gitlab ci", r"azure devops", r"build pipelines?"),
             related=("CI/CD", "Cloud Computing", "Cloud Operations", "Kubernetes & Containers", "Linux", "Git & Version Control")),
    SkillDef("CI/CD", "cloud_devops",
             (r"ci/cd", r"ci/cd pipelines?", r"continuous integration", r"continuous delivery", r"continuous deployment", r"jenkins", r"github actions", r"gitlab ci", r"build pipelines?", r"azure pipelines"),
             kind="tool", related=("DevOps", "Test Automation", "Cloud Operations", "Git & Version Control")),
    SkillDef("Kubernetes & Containers", "cloud_devops",
             (r"kubernetes", r"\bk8s\b", r"docker", r"containeri[sz]ation", r"containers", r"helm", r"openshift", r"ecs", r"eks"),
             kind="tool", related=("Cloud Computing", "DevOps", "Cloud Operations", "Linux")),
    SkillDef("Linux", "cloud_devops",
             (r"\blinux\b", r"\bunix\b", r"bash scripting", r"shell scripting", r"ubuntu", r"red hat", r"rhel"),
             kind="technology", related=("DevOps", "Cloud Operations", "Scripting", "Embedded Systems", "Cybersecurity")),
    SkillDef("Scripting", "software_development",
             (r"scripting", r"bash", r"powershell", r"shell scripts?", r"\bawk\b", r"\bsed\b", r"batch scripts?"),
             related=("Python", "Automation", "Linux", "Test Automation")),
    SkillDef("Automation", "automation",
             (r"automat(?:e|ed|ing|ion) (?:repetitive |manual |workflow|process|tasks?|testing|regression|reports?|pipelines?)", r"workflow automation", r"robotic process automation", r"\brpa\b", r"scripted automation", r"automated (?:workflows?|processes|reports?|solutions?)"),
             related=("Test Automation", "Python", "Scripting", "Process Improvement", "AI Agent Workflows", "DevOps")),
    SkillDef("Machine Learning", "ai_ml",
             (r"machine learning", r"\bml models?\b", r"supervised learning", r"unsupervised learning", r"scikit[\s-]learn", r"xgboost", r"random forest", r"predictive modeling", r"classification models?", r"recommendation systems?", r"regression models?"),
             related=("Deep Learning", "Generative AI & LLMs", "Natural Language Processing", "MLOps", "Statistical Analysis", "Data Science")),
    SkillDef("Deep Learning", "ai_ml",
             (r"deep learning", r"neural networks?", r"pytorch", r"tensorflow", r"keras", r"convolutional", r"transformers? architecture", r"computer vision", r"image recognition"),
             related=("Machine Learning", "Generative AI & LLMs", "Natural Language Processing", "MLOps", "Python")),
    SkillDef("Generative AI & LLMs", "ai_ml",
             (r"generative ai", r"genai", r"large language models?", r"\bllms?\b", r"prompt engineering", r"retrieval[\s-]augmented generation", r"\brag\b", r"langchain", r"llamaindex", r"openai api", r"anthropic api", r"gemini api", r"fine[\s-]tuning (?:llms?|models?)", r"embedding models?"),
             related=("Machine Learning", "Natural Language Processing", "AI Agent Workflows", "Deep Learning", "MLOps", "Prompt Engineering")),
    SkillDef("Prompt Engineering", "ai_ml",
             (r"prompt engineering", r"prompt design", r"prompt templates?", r"system prompts?", r"prompt evaluation"),
             related=("Generative AI & LLMs", "AI Agent Workflows", "Technical Documentation", "Generative AI & LLMs")),
    SkillDef("AI Agent Workflows", "ai_ml",
             (r"ai[\s-]agent", r"agentic (?:workflow|automation|ai|systems?|applications?)", r"agent workflows?", r"model context protocol", r"\bmcp\b", r"multi[\s-]agent", r"tool[\s-]calling", r"ai[\s-]assisted (?:workflow|automation|testing|test case)", r"\bcopilot\b"),
             related=("Generative AI & LLMs", "Automation", "Prompt Engineering", "Workflow Orchestration", "Python")),
    SkillDef("Workflow Orchestration", "ai_ml",
             (r"workflow orchestration", r"orchestrat(?:e|ed|ing|ion) (?:workflows?|pipelines?|agents?)", r"n8n", r"zapier", r"make\.com", r"airflow", r"prefect", r"temporal"),
             related=("Automation", "AI Agent Workflows", "DevOps", "Data Engineering")),
    SkillDef("Natural Language Processing", "ai_ml",
             (r"natural language processing", r"\bnlp\b", r"text mining", r"spacy", r"hugging face", r"\bbert\b", r"sentiment analysis", r"named entity recognition", r"text classification", r"tokenization"),
             related=("Machine Learning", "Deep Learning", "Generative AI & LLMs", "Python")),
    SkillDef("MLOps", "ai_ml",
             (r"mlops", r"mlflow", r"model deployment", r"model monitoring", r"feature stores?", r"model serving", r"sagemaker", r"vertex ai", r"azure machine learning", r"model registry", r"model governance"),
             related=("Machine Learning", "Deep Learning", "Cloud Computing", "DevOps", "Data Engineering")),
    SkillDef("Data Science", "data_analysis",
             (r"data science", r"data scientist", r"predictive analytics", r"forecasting models?", r"customer segmentation", r"churn prediction", r"optimization models?"),
             related=("Machine Learning", "Statistical Analysis", "Python", "Data Analysis", "SQL", "Generative AI & LLMs")),
    SkillDef("R", "data_analysis",
             (r"\br programming\b", r"rstudio", r"r language", r"shiny apps?", r"tidyverse"),
             kind="technology", related=("Statistical Analysis", "Data Analysis", "Data Visualization", "Data Science")),

    # ------------------------------------------------------------------ #
    # Cybersecurity
    # ------------------------------------------------------------------ #
    SkillDef("Cybersecurity", "cybersecurity",
             (r"cybersecurity", r"cyber security", r"information security", r"infosec", r"security operations", r"threat (?:modeling|detection|intelligence|hunting)", r"vulnerability (?:assessment|management|scanning)", r"penetration testing", r"pen testing", r"\bsiem\b", r"security controls?", r"zero trust", r"encryption", r"risk assessments?"),
             related=("Network Security", "Cloud Security", "Incident Response", "Identity & Access Management", "Security Compliance", "Regulatory Compliance")),
    SkillDef("Network Security", "cybersecurity",
             (r"network security", r"firewalls?", r"intrusion detection", r"ids/ips", r"\bvpn\b", r"packet analysis", r"wireshark", r"cisco", r"network monitoring", r"dns security", r"proxy"),
             related=("Cybersecurity", "Cloud Security", "Linux", "Security Operations")),
    SkillDef("Cloud Security", "cybersecurity",
             (r"cloud security", r"cspm", r"aws security", r"azure security", r"cloud compliance", r"security posture"),
             related=("Cybersecurity", "Cloud Computing", "Identity & Access Management", "Security Compliance")),
    SkillDef("Identity & Access Management", "cybersecurity",
             (r"identity and access management", r"\biam\b", r"single sign[\s-]on", r"\bsso\b", r"oauth", r"saml", r"\brbac\b", r"active directory", r"okta", r"privileged access", r"multi[\s-]factor authentication", r"\bmfa\b"),
             kind="technology", related=("Cybersecurity", "Cloud Security", "Network Security", "Security Compliance")),
    SkillDef("Security Operations", "cybersecurity",
             (r"security operations", r"\bsoc\b", r"threat monitoring", r"log analysis", r"incident handling", r"siem monitoring", r"alert triage"),
             related=("Incident Response", "Cybersecurity", "Network Security", "Cloud Operations")),
    SkillDef("Security Compliance", "cybersecurity",
             (r"\bsoc 2\b", r"iso 27001", r"\bnist\b", r"pci dss", r"security audits?", r"security compliance", r"gdpr compliance", r"cis controls", r"risk register", r"third[\s-]party risk"),
             related=("Cybersecurity", "Regulatory Compliance", "Risk Management", "Audit", "Cloud Security")),

    # ------------------------------------------------------------------ #
    # Quality, validation, systems & engineering
    # ------------------------------------------------------------------ #
    SkillDef("Quality Assurance", "quality_compliance",
             (r"quality assurance", r"quality control", r"quality management", r"quality systems?", r"capa", r"corrective and preventive action", r"\bgmp\b", r"good manufacturing practice", r"iso 9001", r"quality audits?", r"non[\s-]conformance", r"nonconformance"),
             related=("Quality Management", "Regulatory Compliance", "Quality Inspection", "Root Cause Analysis", "Process Improvement", "Software Testing")),
    SkillDef("Quality Management", "quality_compliance",
             (r"quality management system", r"\bqms\b", r"iso 9001", r"iso 13485", r"document control", r"quality manual", r"management review"),
             related=("Quality Assurance", "Regulatory Compliance", "Audit", "Technical Documentation")),
    SkillDef("Quality Inspection", "quality_compliance",
             (r"quality inspection", r"dimensional inspection", r"first article inspection", r"\bfai\b", r"in[\s-]process inspection", r"incoming inspection", r"calibration", r"inspection reports?", r"8d", r"root cause corrective action", r"\bcapas?\b"),
             related=("Quality Assurance", "Root Cause Analysis", "Manufacturing Operations", "Regulatory Compliance")),
    SkillDef("Regulatory Compliance", "quality_compliance",
             (r"regulatory compliance", r"regulatory requirements?", r"regulations?", r"\bfda\b", r"\bhipaa\b", r"\bgdpr\b", r"\bsox\b", r"osha", r"joint commission", r"\bcms\b", r"accreditation", r"regulatory (?:submissions?|audits?|filings?)", r"compliance audits?", r"audit readiness"),
             related=("Quality Assurance", "Risk Management", "Technical Documentation", "Security Compliance", "Healthcare Compliance", "Functional Safety")),
    SkillDef("Audit", "finance_accounting",
             (r"internal audit", r"external audit", r"audit(?:s|ing|ed)? (?:preparation|readiness|reports?|procedures?|findings)", r"internal controls?", r"control testing", r"sox compliance", r"financial audits?", r"\baudit\b"),
             related=("Financial Reporting", "Regulatory Compliance", "Risk Management", "Security Compliance", "Quality Management")),
    SkillDef("Software Testing", "validation_testing",
             (r"software testing", r"test(?:ing)? (?:cases?|plans?|scenarios?|suites?|execution|procedures?|strategies?)", r"regression testing", r"functional testing", r"system testing", r"integration testing", r"end[\s-]to[\s-]end testing", r"unit testing", r"user acceptance testing", r"\buat\b", r"manual testing", r"exploratory testing", r"test coverage", r"sanity testing", r"smoke testing", r"stability testing", r"quality assurance testing"),
             related=("Test Automation", "Defect Triage", "Test Management", "Quality Assurance", "Validation & Verification", "Root Cause Analysis")),
    SkillDef("Test Automation", "validation_testing",
             (r"test automation", r"automated (?:testing|tests?|test suites?|regression|stability|test cases?|validation)", r"automation (?:templates?|frameworks?|suites?|scripts?)", r"\bselenium\b", r"\bplaywright\b", r"\bcypress\b", r"\bappium\b", r"data[\s-]driven testing", r"slash[\s-]based", r"gherkin", r"cucumber", r"pytest", r"behavior[\s-]driven development", r"\bbdd\b", r"test harness"),
             related=("Software Testing", "Python", "Automation", "CI/CD", "Test Management", "Java", "JavaScript")),
    SkillDef("Test Management", "validation_testing",
             (r"test management", r"testrail", r"test strategy", r"test plans?", r"test case (?:design|development|authoring|creation|management)", r"authored .{0,20}test cases?", r"test coverage", r"defect (?:tracking|management|trends?)", r"\bjira\b", r"\bzephyr\b", r"requirements[\s-]to[\s-]test"),
             kind="skill", related=("Software Testing", "Test Automation", "Requirements Management", "Defect Triage", "Validation & Verification")),
    SkillDef("Validation & Verification", "validation_testing",
             (r"(?:system|software|component|vehicle|product|design|process|equipment|computer system) validation", r"validation (?:activities|engineer|testing|scenarios?|status|efforts?|cycles?)", r"verification and validation", r"\bv&v\b", r"validated .{0,40}(?:requirements?|features?|systems?|functionality|behavior)", r"bench testing", r"vehicle[\s-]level testing", r"stability and regression testing", r"test bench(?:es)?", r"feature validation"),
             related=("Integration Validation", "Software Testing", "Test Automation", "Hardware-in-the-Loop (HIL)", "Test Management", "Regulatory Compliance")),
    SkillDef("Integration Validation", "validation_testing",
             (r"integration (?:and )?validation", r"systems? integration", r"system integration", r"integration testing", r"hardware[/ -]software integration", r"hardware and software", r"software integration", r"interface (?:validation|testing|control)", r"end[\s-]to[\s-]end validation"),
             related=("Validation & Verification", "Systems Engineering", "Embedded Systems", "Hardware-in-the-Loop (HIL)", "Software Testing")),
    SkillDef("Hardware-in-the-Loop (HIL)", "validation_testing",
             (r"hardware[\s-]in[\s-]the[\s-]loop", r"\bhil\b", r"software[\s-]in[\s-]the[\s-]loop", r"\bsil\b", r"\bdspace\b", r"test benches?", r"bench (?:testing|setup|environment)", r"real[\s-]time simulation", r"mx[\s-]suite", r"mxvdev", r"veristand", r"\bvtd\b", r"subsystem simulation"),
             kind="skill", related=("Validation & Verification", "Model-Based Design", "Embedded Systems", "Test Automation", "Automotive Systems")),
    SkillDef("Model-Based Design", "systems_engineering",
             (r"model[\s-]based (?:design|simulation|development|systems engineering)", r"matlab", r"simulink", r"stateflow", r"simulation models?", r"real[\s-]time simulation", r"simulation", r"labview", r"\bmbse\b", r"\bsysml\b"),
             kind="tool", related=("Hardware-in-the-Loop (HIL)", "Systems Engineering", "Validation & Verification", "Automotive Systems", "Data Analysis")),
    SkillDef("Systems Engineering", "systems_engineering",
             (r"systems engineering", r"system architecture", r"systems architecture", r"system design", r"systems integration", r"system integration", r"system[\s-]level", r"v[\s-]model", r"system requirements", r"architecture (?:reviews?|specifications?)", r"high[\s-]level design", r"\bhld\b", r"requirements and architecture", r"technical risk"),
             related=("Requirements Management", "Integration Validation", "Software Architecture", "Validation & Verification", "Functional Safety", "Systems Architecture")),
    SkillDef("Requirements Management", "systems_engineering",
             (r"requirements management", r"requirements (?:engineering|analysis|elicitation|traceability|gathering|documentation|prioritization)", r"traceability matrix", r"requirements traceability", r"requirement[\s-]to[\s-]test", r"\bjama\b", r"\bdoors\b", r"ibm doors", r"user stories", r"\brtm\b"),
             kind="skill", related=("Systems Engineering", "Business Analysis", "Test Management", "Agile & Scrum", "Technical Documentation")),
    SkillDef("Systems Architecture", "systems_engineering",
             (r"systems architecture", r"system architects?", r"architectural (?:reviews?|specifications?|requirements?)", r"interface specifications?", r"system interfaces?"),
             related=("Systems Engineering", "Software Architecture", "Requirements Management", "Integration Validation")),
    SkillDef("Functional Safety", "quality_compliance",
             (r"functional safety", r"iso 26262", r"\basil\b", r"iec 61508", r"iso 13849", r"safety analysis", r"safety critical", r"\bsotif\b", r"hazard analysis", r"\bfmea\b", r"\bfmeca\b"),
             related=("Risk Management", "Automotive Systems", "Regulatory Compliance", "Reliability Engineering", "Quality Assurance", "Aerospace Engineering")),
    SkillDef("Reliability Engineering", "quality_compliance",
             (r"reliability engineering", r"reliability analysis", r"failure analysis", r"\bmtbf\b", r"weibull", r"maintainability", r"reliability testing", r"failure modes?", r"degradation analysis"),
             related=("Root Cause Analysis", "Functional Safety", "Quality Assurance", "Statistical Analysis", "Aerospace Engineering")),
    SkillDef("Embedded Systems", "embedded_systems",
             (r"embedded systems?", r"embedded software", r"firmware", r"microcontrollers?", r"arduino", r"\brtos\b", r"\bqnx\b", r"aosp", r"android automotive", r"android aos", r"multi[\s-]os", r"operating systems?", r"bootloader", r"device drivers?", r"board bring[\s-]up", r"electronic control units?", r"\becus?\b"),
             related=("Automotive Systems", "C/C++", "Hardware-Software Integration", "Integration Validation", "Linux", "Embedded Software")),
    SkillDef("Embedded Software", "embedded_systems",
             (r"embedded software", r"firmware development", r"bare[\s-]metal", r"interrupts?", r"low[\s-]level", r"memory management", r"real[\s-]time operating"),
             related=("Embedded Systems", "C/C++", "Software Development", "Linux")),
    SkillDef("Automotive Systems", "automotive",
             (r"automotive", r"vehicles?", r"in[\s-]vehicle", r"infotainment", r"\badas\b", r"\bhmi\b", r"powertrain", r"chassis", r"body control", r"canalyzer", r"\bcanoe\b", r"vehicle spy", r"vector (?:can|vn|tool)", r"can[\s/-]?fd", r"\bcan bus\b", r"can[\s-]based", r"\bautosar\b", r"some/ip", r"\bdoip\b", r"\buds\b", r"vehicle (?:systems?|programs?|platforms?|networks?|testing)", r"production vehicles?", r"connected vehicles?", r"electric vehicles?", r"\bev\b (?:platforms?|systems?)", r"software[\s-]defined vehicle", r"\bsdv\b", r"over[\s-]the[\s-]air", r"\bota\b updates?"),
             related=("Embedded Systems", "Validation & Verification", "Hardware-in-the-Loop (HIL)", "Functional Safety", "Model-Based Design", "Hardware-Software Integration")),
    SkillDef("Hardware-Software Integration", "embedded_systems",
             (r"hardware[/ -]software integration", r"hardware and software integration", r"hw/sw integration", r"hardware integration", r"sensor integration", r"electrical integration", r"wiring harness", r"oscilloscopes?", r"digital multimeters?", r"multimeters?", r"data acquisition", r"\bdaq\b", r"signal (?:monitoring|acquisition|analysis|behavior)", r"sensors?", r"actuators?", r"can interfaces?", r"communication interfaces?"),
             related=("Integration Validation", "Embedded Systems", "Troubleshooting", "Systems Engineering", "Automotive Systems", "Validation & Verification")),
    SkillDef("Mechanical Engineering", "engineering_design",
             (r"mechanical engineering", r"mechanical design", r"thermodynamics", r"fluid (?:dynamics|mechanics)", r"finite element", r"\bfea\b", r"solid mechanics", r"hvac", r"thermal analysis", r"structural analysis", r"dfm", r"design for manufactur\w*", r"tolerance analysis", r"gd&t"),
             related=("CAD & 3D Modeling", "Manufacturing Operations", "Engineering Design", "Aerospace Engineering")),
    SkillDef("CAD & 3D Modeling", "engineering_design",
             (r"solidworks", r"autocad", r"catia", r"fusion 360", r"creo", r"siemens nx", r"ansys", r"\bcad\b", r"3d modeling", r"technical drawings?", r"blueprints?", r"revit", r"sketchup"),
             kind="tool", related=("Mechanical Engineering", "Aerospace Engineering", "Manufacturing Operations")),
    SkillDef("Electrical Engineering", "engineering_design",
             (r"electrical engineering", r"circuit design", r"\bpcb\b", r"power electronics", r"electrical schematics?", r"plc programming", r"\bplcs?\b", r"ladder logic", r"motor controls?", r"control systems?", r"instrumentation"),
             related=("Embedded Systems", "Hardware-Software Integration", "Manufacturing Operations", "Automation")),
    SkillDef("Aerospace Engineering", "aerospace",
             (r"aerospace", r"aircraft", r"avionics", r"airworthiness", r"do[\s-]178", r"do[\s-]254", r"arp4754", r"as9100", r"\bfaa\b", r"\beasa\b", r"flight test", r"aerodynamics", r"propulsion", r"spacecraft", r"satellites?", r"defense systems?"),
             related=("Systems Engineering", "Functional Safety", "Quality Management", "Mechanical Engineering", "Embedded Systems", "Reliability Engineering")),

    # ------------------------------------------------------------------ #
    # Manufacturing, operations, supply chain
    # ------------------------------------------------------------------ #
    SkillDef("Manufacturing Operations", "manufacturing",
             (r"manufacturing (?:operations|processes?|engineering|environment)", r"production (?:line|floor|operations?|processes?|environment|schedules?)", r"assembly (?:line|operations?|processes?)", r"shop floor", r"\boee\b", r"takt time", r"line balancing", r"work instructions?", r"lean manufacturing", r"fabrication", r"welding", r"machining", r"production targets?", r"manufacturing"),
             related=("Lean Six Sigma", "Process Improvement", "Production Planning", "Quality Inspection", "Equipment Maintenance", "Operations Management")),
    SkillDef("Production Planning", "manufacturing",
             (r"production planning", r"production scheduling", r"capacity planning", r"material planning", r"master scheduling", r"demand planning", r"inventory planning", r"staff scheduling", r"shift scheduling", r"workforce scheduling"),
             related=("Supply Chain Management", "Manufacturing Operations", "Operations Management", "Inventory Management")),
    SkillDef("Equipment Maintenance", "manufacturing",
             (r"preventive maintenance", r"predictive maintenance", r"equipment maintenance", r"machine maintenance", r"maintenance schedules?", r"cmms", r"hydraulics?", r"pneumatics?", r"calibration", r"equipment repair", r"downtime reduction", r"machine reliability"),
             related=("Troubleshooting", "Manufacturing Operations", "Electrical Engineering", "Mechanical Engineering", "Root Cause Analysis")),
    SkillDef("Supply Chain Management", "supply_chain",
             (r"supply chain", r"logistics", r"warehousing", r"warehouse management", r"\bwms\b", r"freight", r"distribution (?:center|network|operations)", r"shipping and receiving", r"inventory management", r"inventory control", r"cycle counts?", r"stock accuracy", r"order fulfillment", r"fulfillment"),
             related=("Vendor & Supplier Management", "Production Planning", "Inventory Management", "Operations Management", "Manufacturing Operations")),
    SkillDef("Inventory Management", "supply_chain",
             (r"inventory management", r"inventory control", r"cycle counts?", r"stock accuracy", r"stock levels?", r"inventory accuracy", r"inventory optimization", r"abc analysis", r"inventory audits?"),
             related=("Supply Chain Management", "Production Planning", "Operations Management", "Warehouse Operations")),
    SkillDef("Warehouse Operations", "supply_chain",
             (r"warehouse operations", r"warehouse management", r"\bwms\b", r"shipping and receiving", r"receiving", r"order picking", r"packing", r"forklift", r"distribution center"),
             related=("Supply Chain Management", "Inventory Management", "Manufacturing Operations", "Operations Management")),
    SkillDef("Operations Management", "operations_improvement",
             (r"operations management", r"daily operations", r"operational efficiency", r"operational excellence", r"site operations", r"branch operations", r"business operations", r"resource planning", r"staffing plans?", r"cost reduction", r"expense management"),
             related=("Process Improvement", "Team Leadership", "Budgeting & Forecasting", "Manufacturing Operations", "Supply Chain Management", "Project Management")),
    SkillDef("ERP Systems", "operations_improvement",
             (r"\bsap\b", r"oracle erp", r"netsuite", r"quickbooks", r"workday", r"microsoft dynamics", r"\berp\b", r"jd edwards", r"peoplesoft", r"infor"),
             kind="tool", related=("Supply Chain Management", "Financial Reporting", "HR Operations", "Inventory Management", "Data Analysis")),

    # ------------------------------------------------------------------ #
    # Finance & accounting
    # ------------------------------------------------------------------ #
    SkillDef("Financial Reporting", "finance_accounting",
             (r"financial reporting", r"month[\s-]end close", r"general ledger", r"\bgaap\b", r"\bifrs\b", r"journal entries", r"trial balance", r"financial statements?", r"balance sheet", r"income statement", r"consolidations?", r"close process", r"revenue recognition", r"fixed assets?", r"equity"),
             related=("Account Reconciliation", "Budgeting & Forecasting", "Audit", "Cost Accounting", "Accounting Operations", "ERP Systems")),
    SkillDef("Account Reconciliation", "finance_accounting",
             (r"reconciliations?", r"reconciled", r"bank reconciliation", r"balance sheet reconciliation", r"general ledger reconciliation", r"cash application"),
             related=("Financial Reporting", "Accounting Operations", "Audit", "Data Analysis")),
    SkillDef("Accounts Payable & Receivable", "finance_accounting",
             (r"accounts payable", r"accounts receivable", r"invoicing", r"invoice processing", r"billing", r"collections", r"cash application", r"vendor payments?", r"customer payments?", r"credit memos?", r"chargebacks?"),
             related=("Accounting Operations", "Account Reconciliation", "Financial Reporting", "ERP Systems", "Customer Service")),
    SkillDef("Accounting Operations", "finance_accounting",
             (r"accounting", r"bookkeeping", r"payroll", r"payroll processing", r"sales tax", r"\bvat\b", r"\bgst\b", r"tax (?:returns?|filings?|compliance|preparation)", r"corporate tax", r"payroll tax", r"month[\s-]end", r"year[\s-]end", r"accounts"),
             related=("Financial Reporting", "Accounts Payable & Receivable", "Account Reconciliation", "Tax Compliance", "Payroll", "ERP Systems")),
    SkillDef("Tax Compliance", "finance_accounting",
             (r"tax compliance", r"tax (?:returns?|filings?|preparation|planning)", r"corporate tax", r"income tax", r"sales tax", r"payroll tax", r"\bvat\b returns?", r"\bgst\b returns?", r"tax audits?", r"tax provision"),
             related=("Financial Reporting", "Accounting Operations", "Regulatory Compliance", "Audit")),
    SkillDef("Cost Accounting", "finance_accounting",
             (r"cost accounting", r"standard costing", r"cost analysis", r"variance analysis", r"inventory accounting", r"bill of materials", r"\bbom\b", r"\bcogs\b", r"job costing", r"margin analysis", r"product costing"),
             related=("Financial Reporting", "Budgeting & Forecasting", "Manufacturing Operations", "Operations Management", "Data Analysis")),
    SkillDef("Payroll", "finance_accounting",
             (r"payroll processing", r"payroll administration", r"multi[\s-]state payroll", r"payroll", r"\badp\b", r"gusto", r"paychex", r"payroll compliance", r"payroll taxes?"),
             related=("Accounting Operations", "HR Operations", "Tax Compliance", "Benefits Administration")),
    SkillDef("Financial Analysis", "finance_accounting",
             (r"financial analysis", r"financial modeling", r"cash flow", r"forecasting", r"variance analysis", r"\broi\b analysis", r"investment analysis", r"valuation", r"dcf", r"scenario analysis", r"financial planning", r"fp&a"),
             related=("Budgeting & Forecasting", "Financial Reporting", "Data Analysis", "Excel & Spreadsheets", "Cost Accounting")),

    # ------------------------------------------------------------------ #
    # Healthcare
    # ------------------------------------------------------------------ #
    SkillDef("Patient Care", "healthcare_clinical",
             (r"patient care", r"direct patient care", r"bedside care", r"vital signs?", r"medication administration", r"medication reconciliation", r"iv therapy", r"wound care", r"catheter", r"telemetry", r"med[\s-]surg", r"post[\s-]operative", r"icu", r"emergency department", r"\bbls\b", r"\bacls\b", r"\bpals\b", r"registered nurse", r"\brn\b", r"nursing care", r"care plans?", r"adl"),
             related=("Patient Assessment", "Clinical Documentation", "Care Coordination", "Patient Education", "Infection Control", "Electronic Health Records (EHR)")),
    SkillDef("Patient Assessment", "healthcare_clinical",
             (r"patient assessments?", r"physical assessments?", r"clinical assessments?", r"triage", r"health assessments?", r"risk assessments? \(patients", r"nursing assessments?", r"diagnostic (?:tests?|procedures?)", r"vital signs? monitoring"),
             related=("Patient Care", "Clinical Documentation", "Care Coordination", "Critical Care")),
    SkillDef("Clinical Documentation", "healthcare_ops",
             (r"clinical documentation", r"charting", r"chart audits?", r"medical records?", r"documentation (?:accuracy|compliance|standards?)", r"ehr documentation", r"soap notes?", r"patient charts?"),
             related=("Electronic Health Records (EHR)", "Patient Care", "Regulatory Compliance", "Healthcare Compliance", "Medical Coding")),
    SkillDef("Electronic Health Records (EHR)", "healthcare_ops",
             (r"\bepic\b", r"\bcerner\b", r"\bmeditech\b", r"athenahealth", r"\bnextgen\b", r"\behr\b", r"\bemr\b", r"electronic health records?", r"electronic medical records?"),
             kind="tool", related=("Clinical Documentation", "Patient Care", "Healthcare Compliance", "Medical Coding", "HIPAA Compliance")),
    SkillDef("Care Coordination", "healthcare_ops",
             (r"care coordination", r"discharge planning", r"case management", r"patient advocacy", r"multidisciplinary (?:care )?teams?", r"interdisciplinary (?:care )?teams?", r"care transitions?", r"referrals?", r"care plans?"),
             related=("Patient Care", "Patient Education", "Stakeholder Communication", "Healthcare Compliance", "Utilization Review")),
    SkillDef("Patient Education", "healthcare_clinical",
             (r"patient education", r"patient teaching", r"health education", r"counseled patients?", r"discharge instructions?", r"educated patients?", r"patient and family education", r"family education"),
             related=("Patient Care", "Care Coordination", "Stakeholder Communication", "Training & Mentoring")),
    SkillDef("Infection Control", "healthcare_clinical",
             (r"infection control", r"infection prevention", r"sterile (?:technique|field)", r"aseptic technique", r"isolation precautions?", r"hand hygiene", r"personal protective equipment", r"\bppe\b", r"sterilization"),
             related=("Patient Care", "Healthcare Compliance", "Quality Assurance", "Patient Safety")),
    SkillDef("Healthcare Compliance", "healthcare_ops",
             (r"hipaa", r"joint commission", r"patient safety", r"quality measures?", r"accreditation", r"center for medicare", r"\bcms\b (?:regulations?|guidelines?|requirements?)", r"healthcare compliance", r"regulatory surveys?", r"medicare", r"medicaid", r"reimbursement", r"utilization review"),
             related=("Regulatory Compliance", "Quality Assurance", "Clinical Documentation", "Care Coordination", "Risk Management")),
    SkillDef("Medical Coding", "healthcare_ops",
             (r"medical coding", r"\bicd[\s-]?10\b", r"\bcpt\b codes?", r"claim submission", r"claims processing", r"revenue cycle", r"medical billing", r"coding audits?"),
             related=("Clinical Documentation", "Healthcare Compliance", "Accounts Payable & Receivable", "Electronic Health Records (EHR)")),
    SkillDef("Critical Care", "healthcare_clinical",
             (r"critical care", r"\bicu\b", r"intensive care", r"emergency nursing", r"emergency department", r"\ber\b nursing", r"trauma care", r"ventilator", r"life support", r"code blue"),
             related=("Patient Care", "Patient Assessment", "Clinical Documentation", "Care Coordination")),
    SkillDef("Patient Safety", "healthcare_ops",
             (r"patient safety", r"safety events?", r"quality improvement", r"incident reports?", r"fall prevention", r"medication safety", r"never events?"),
             related=("Healthcare Compliance", "Infection Control", "Quality Assurance", "Root Cause Analysis", "Risk Management", "Clinical Documentation")),

    # ------------------------------------------------------------------ #
    # Marketing, product, UX, sales, customer, HR, education, business
    # ------------------------------------------------------------------ #
    SkillDef("Digital Marketing", "marketing",
             (r"digital marketing", r"content marketing", r"social media", r"\bseo\b", r"\bsem\b", r"\bppc\b", r"email marketing", r"campaign (?:management|strategy|planning|execution|optimization)", r"marketing strategy", r"brand (?:strategy|management|awareness)", r"copywriting", r"content strategy", r"go[\s-]to[\s-]market", r"marketing campaigns?", r"growth marketing", r"lead nurturing"),
             related=("Marketing Analytics", "Product Management", "Stakeholder Communication", "Sales & Business Development", "Event Marketing")),
    SkillDef("Marketing Analytics", "marketing",
             (r"marketing analytics", r"campaign performance", r"conversion rates?", r"cost per acquisition", r"\bcpa\b", r"\broas\b", r"\bctr\b", r"attribution", r"google analytics", r"\bga4\b", r"marketo", r"hubspot", r"marketing automation", r"salesforce marketing cloud", r"a/b tests? on (?:ads|campaigns|emails)", r"email performance", r"funnel analysis", r"customer acquisition"),
             related=("Digital Marketing", "Data Analysis", "Product Analytics", "Reporting & Dashboards", "SQL")),
    SkillDef("Event Marketing", "marketing",
             (r"event marketing", r"event planning", r"trade shows?", r"industry conferences?", r"conference booths?", r"webinars?", r"field marketing", r"sponsorships?", r"brand activations?"),
             related=("Digital Marketing", "Project Management", "Stakeholder Communication", "Vendor & Supplier Management")),
    SkillDef("Product Management", "product",
             (r"product management", r"product roadmap", r"product strategy", r"product discovery", r"product requirements?", r"\bprds?\b", r"product vision", r"product launches?", r"product lifecycle", r"backlog prioritization", r"feature prioritization", r"roadmap planning", r"go[\s-]to[\s-]market strategy"),
             related=("Agile & Scrum", "Stakeholder Communication", "UX Design & Research", "Data Analysis", "Product Analytics", "Business Analysis", "Project Management")),
    SkillDef("Product Analytics", "product",
             (r"product analytics", r"amplitude", r"mixpanel", r"funnel analysis", r"retention analysis", r"cohort analysis", r"product metrics?", r"north star metric", r"feature adoption", r"conversion funnels?", r"experimentation"),
             related=("Data Analysis", "Product Management", "SQL", "Statistical Analysis", "Marketing Analytics")),
    SkillDef("UX Design & Research", "design_ux",
             (r"user research", r"ux research", r"usability testing", r"user interviews?", r"customer interviews?", r"personas?", r"journey mapping", r"wirefram(?:es?|ing)", r"prototyping", r"design thinking", r"figma", r"user[\s-]centered design", r"user experience", r"ui/ux", r"interaction design", r"accessibility"),
             related=("Product Management", "Stakeholder Communication", "Data Analysis", "HTML & CSS", "Product Analytics")),
    SkillDef("Sales & Business Development", "sales",
             (r"business development", r"sales", r"account management", r"lead generation", r"pipeline management", r"quota", r"salesforce", r"\bcrm\b", r"client relationships?", r"client management", r"customer relationships?", r"new business", r"upsell", r"cross[\s-]sell", r"territory management", r"revenue growth", r"closing deals?", r"proposals?", r"rFP responses?"),
             related=("Negotiation", "Stakeholder Communication", "Customer Service", "Marketing Analytics", "Digital Marketing")),
    SkillDef("Customer Service", "customer",
             (r"customer service", r"customer support", r"client services?", r"call center", r"contact center", r"customer satisfaction", r"\bcsat\b", r"escalations?", r"complaint (?:resolution|handling)", r"customer inquiries", r"customer experience", r"customer care", r"help desk", r"service desk", r"\bsla\b (?:compliance|targets?|adherence)"),
             related=("Stakeholder Communication", "Troubleshooting", "Sales & Business Development", "Process Improvement", "CRM Administration")),
    SkillDef("CRM Administration", "customer",
             (r"salesforce", r"hubspot", r"zoho", r"dynamics 365", r"\bcrm\b (?:administration|management|data|hygiene|reporting)", r"customer relationship management", r"client relationship management"),
             kind="tool", related=("Customer Service", "Sales & Business Development", "Marketing Analytics", "Data Analysis")),
    SkillDef("Talent Acquisition", "hr",
             (r"talent acquisition", r"recruiting", r"recruitment", r"full[\s-]cycle recruiting", r"candidate sourcing", r"candidate experience", r"interviewing", r"hiring managers?", r"applicant tracking", r"\bats\b", r"greenhouse", r"lever", r"linkedin recruiter", r"job offers?", r"offer negotiation", r"talent pipelining", r"onboarding"),
             related=("HR Operations", "Stakeholder Communication", "Employer Branding", "Learning & Development", "Negotiation")),
    SkillDef("HR Operations", "hr",
             (r"human resources", r"hr operations", r"people operations", r"employee relations", r"employee engagement", r"employee lifecycle", r"benefits administration", r"performance management", r"compensation", r"\bhris\b", r"\bfmla\b", r"\beeo\b", r"hr (?:policies|policy|compliance|programs?)", r"onboarding", r"offboarding", r"personnel files?", r"employee handbooks?"),
             related=("Talent Acquisition", "Payroll", "Benefits Administration", "Learning & Development", "HRIS Administration", "Regulatory Compliance")),
    SkillDef("Learning & Development", "hr",
             (r"learning and development", r"learning & development", r"\bl&d\b", r"training programs?", r"instructional design", r"e[\s-]learning", r"learning management systems?", r"\blms\b", r"talent development", r"leadership development", r"training needs analysis", r"curriculum development"),
             related=("Training & Mentoring", "Curriculum Design", "HR Operations", "Instructional Design")),
    SkillDef("Benefits Administration", "hr",
             (r"benefits administration", r"benefits (?:enrollment|administration|programs?|reconciliation)", r"open enrollment", r"401\(?k\)?", r"health and welfare plans?", r"leave of absence", r"\bfmla\b", r"cobra", r"benefits compliance"),
             related=("HR Operations", "Payroll", "Regulatory Compliance", "Vendor & Supplier Management", "HRIS Administration")),
    SkillDef("HRIS Administration", "hr",
             (r"\bworkday\b", r"\bhris\b", r"successfactors", r"adp workforce", r"paylocity", r"bamboohr", r"\bukg\b", r"peoplesoft", r"oracle hcm"),
             kind="tool", related=("HR Operations", "Payroll", "Benefits Administration", "Data Analysis", "ERP Systems")),
    SkillDef("Employer Branding", "hr",
             (r"employer brand\w*", r"recruitment marketing", r"talent brand", r"candidate (?:engagement|experience)"),
             related=("Talent Acquisition", "Digital Marketing", "Stakeholder Communication")),
    SkillDef("Curriculum Design", "education",
             (r"curriculum (?:design|development|mapping|planning)", r"lesson plans?", r"unit plans?", r"learning objectives", r"instructional design", r"differentiated instruction", r"backward design", r"standards alignment", r"learning standards?", r"scope and sequence"),
             related=("Classroom Instruction", "Student Assessment", "Learning & Development", "Instructional Design", "Training & Mentoring")),
    SkillDef("Classroom Instruction", "education",
             (r"classroom (?:management|instruction|teaching)", r"lesson delivery", r"taught", r"teaching", r"instruct(?:ed|ing|ion|or)? (?:students|classes|learners|undergraduate|high school|middle school|elementary)", r"student engagement", r"k[\s-]12", r"elementary education", r"secondary education", r"higher education", r"tutoring", r"co[\s-]teach\w*", r"student learning"),
             related=("Curriculum Design", "Student Assessment", "Student & Family Communication", "Training & Mentoring", "Classroom Technology")),
    SkillDef("Student Assessment", "education",
             (r"student assessment", r"formative assessment", r"summative assessment", r"student data", r"data[\s-]driven instruction", r"standardized testing", r"student achievement", r"learning outcomes", r"grading", r"rubrics?", r"\biep\b", r"academic interventions?", r"progress monitoring"),
             related=("Classroom Instruction", "Curriculum Design", "Data Analysis", "Student & Family Communication")),
    SkillDef("Student & Family Communication", "education",
             (r"parent(?:[\s-]teacher)? (?:communication|conferences|engagement|involvement)", r"family engagement", r"family communication", r"student support", r"counseling", r"advisory", r"student clubs?", r"student activities"),
             related=("Classroom Instruction", "Stakeholder Communication", "Student Assessment", "Care Coordination")),
    SkillDef("Classroom Technology", "education",
             (r"google classroom", r"canvas lms", r"blackboard", r"schology", r"seesaw", r"nearpod", r"smartboard", r"interactive whiteboards?", r"edtech", r"learning management systems?", r"lms", r"online teaching", r"virtual instruction", r"blended learning"),
             kind="tool", related=("Classroom Instruction", "Curriculum Design", "Instructional Design", "Learning & Development")),
    SkillDef("Instructional Design", "education",
             (r"instructional design", r"e[\s-]learning development", r"course design", r"learning experience design", r"storyboarding", r"addie", r"articulate storyline", r"captivate", r"training curriculum", r"learning assessments?"),
             related=("Curriculum Design", "Learning & Development", "Classroom Technology", "Technical Documentation")),
    SkillDef("Business Analysis", "business_analysis",
             (r"business analysis", r"business analyst", r"process mapping", r"process documentation", r"gap analysis", r"stakeholder workshops?", r"business requirements?", r"\bbrd\b", r"\bfrd\b", r"use cases?", r"current state", r"future state", r"requirements workshops?", r"as[\s-]is", r"to[\s-]be"),
             related=("Requirements Management", "Process Improvement", "Data Analysis", "Stakeholder Communication", "Project Management", "Product Management")),
    SkillDef("Strategic Planning", "business_analysis",
             (r"strategic planning", r"business strategy", r"market research", r"competitive analysis", r"market analysis", r"swot", r"okrs?", r"business cases?", r"operating model", r"growth strategy", r"due diligence", r"management consulting", r"roadmap development", r"scenario planning"),
             related=("Business Analysis", "Data Analysis", "Stakeholder Communication", "Budgeting & Forecasting", "Project Management")),
]

SKILLS: dict[str, SkillDef] = {s.name: s for s in _SKILL_LIST}


def _alias_regex(alias: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9])(?:{alias})(?![A-Za-z0-9])", re.IGNORECASE)


_COMPILED: dict[str, list[re.Pattern[str]]] = {
    name: [_alias_regex(a) for a in sdef.aliases] for name, sdef in SKILLS.items()
}

# Public alias strings used by the job parser to find "required skill" phrasings
# even when they are not in the curated taxonomy.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def get_skill(name: str) -> SkillDef | None:
    return SKILLS.get(name)


def skill_names() -> list[str]:
    return list(SKILLS.keys())


def family_label(family: str) -> str:
    return FAMILY_LABELS.get(family, family.replace("_", " ").title())


# Short labels that are too ambiguous for free-text matching but unambiguous when
# they appear verbatim as a skill label (e.g. in a resume skills list or job skills).
EXACT_ALIASES: dict[str, str] = {
    "can": "Automotive Systems", "canfd": "Automotive Systems", "can-fd": "Automotive Systems",
    "can fd": "Automotive Systems", "lin": "Automotive Systems", "some/ip": "Automotive Systems",
    "someip": "Automotive Systems", "uds": "Automotive Systems", "doip": "Automotive Systems",
    "flexray": "Automotive Systems", "automotive ethernet": "Automotive Systems",
    "mx-suite": "Hardware-in-the-Loop (HIL)", "mxvdev": "Hardware-in-the-Loop (HIL)",
    "hils": "Hardware-in-the-Loop (HIL)", "sil": "Hardware-in-the-Loop (HIL)",
    "v&v": "Validation & Verification", "v & v": "Validation & Verification",
    "power bi": "Reporting & Dashboards", "powerbi": "Reporting & Dashboards",
    "postman": "REST APIs", "jmeter": "Test Automation", "selenium webdriver": "Test Automation",
    "iso 26262": "Functional Safety", "autosar": "Automotive Systems", "autosar classic": "Automotive Systems",
    "autosar adaptive": "Automotive Systems", "jira": "Test Management",
    "ms project": "Project Management", "microsoft project": "Project Management",
}


def resolve_skill(name: str) -> str | None:
    """Map a free-text skill label to a canonical taxonomy skill, if known.

    Exact labels win, then the longest matching alias (so "Python Test
    Automation" resolves to Test Automation, not Python).
    """
    candidate = (name or "").strip()
    if not candidate:
        return None
    if candidate in SKILLS:
        return candidate
    low = candidate.lower()
    for cname in SKILLS:
        if cname.lower() == low:
            return cname
    if low in EXACT_ALIASES:
        return EXACT_ALIASES[low]
    best_len = 0
    best_name: str | None = None
    for cname, patterns in _COMPILED.items():
        for pat in patterns:
            m = pat.search(candidate)
            if m:
                score = len(m.group(0)) + (1000 if pat.fullmatch(candidate) else 0)
                if score > best_len:
                    best_len, best_name = score, cname
            if best_name == cname and pat.fullmatch(candidate):
                break
    return best_name


def is_tool_skill(name: str) -> bool:
    sdef = SKILLS.get(name)
    return bool(sdef and sdef.kind in ("tool", "technology"))


def sentence_around(text: str, start: int, end: int, max_len: int = 320) -> str:
    """Return the sentence (or line) containing the character span."""
    if not text:
        return ""
    left_boundaries = [text.rfind(ch, 0, start) for ch in ".!?\n"]
    left = max(left_boundaries) + 1
    right_candidates = [i for i in (text.find(".", end), text.find("\n", end)) if i != -1]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    snippet = text[left:right].strip()
    snippet = re.sub(r"\s+", " ", snippet)
    if len(snippet) > max_len:
        # keep the match in view
        rel = max(0, start - left)
        lo = max(0, rel - max_len // 2)
        snippet = ("…" if lo > 0 else "") + snippet[lo:lo + max_len].strip() + "…"
    return snippet


def find_skills(text: str) -> list[dict]:
    """Detect taxonomy skills in free text with an evidence excerpt for each."""
    if not text:
        return []
    found: dict[str, dict] = {}
    for name, patterns in _COMPILED.items():
        for pat in patterns:
            m = pat.search(text)
            if m:
                sdef = SKILLS[name]
                found[name] = {
                    "name": name,
                    "family": sdef.family,
                    "kind": sdef.kind,
                    "matched": m.group(0),
                    "excerpt": sentence_around(text, m.start(), m.end()),
                }
                break
    return list(found.values())


def find_skill_mentions(text: str) -> list[dict]:
    """All alias hits (deduplicated by canonical skill), useful for gap checks."""
    return find_skills(text)


def transferable_bridges(have_skills: list[str] | set[str], target_skill: str) -> list[dict]:
    """Find skills the user already has that bridge to a target skill."""
    bridges: list[dict] = []
    target = SKILLS.get(target_skill)
    have = set(have_skills or [])
    if target is None:
        return bridges
    # Direct alias of the target skill is handled by callers as a direct match.
    for existing in have:
        if existing == target_skill:
            continue
        edef = SKILLS.get(existing)
        if edef is None:
            continue
        same_family = edef.family == target.family
        explicit = existing in target.related or target_skill in edef.related
        if same_family or explicit:
            strength = 0.65 if (same_family and explicit) else (0.55 if same_family else 0.45)
            why_parts = []
            if same_family:
                why_parts.append(f"both sit in the {family_label(target.family)} skill family")
            if explicit:
                why_parts.append("these skills are closely related in practice")
            bridges.append({
                "from_skill": existing,
                "to_skill": target_skill,
                "strength": strength,
                "why": f"{existing} → {target_skill}: " + "; ".join(why_parts) + ".",
            })
    bridges.sort(key=lambda b: -b["strength"])
    return bridges[:3]


# ---------------------------------------------------------------------- #
# Action verbs and weak phrasing used by resume quality / studio
# ---------------------------------------------------------------------- #
STRONG_ACTION_VERBS: set[str] = {
    "accelerated", "achieved", "acquired", "adapted", "administered", "advanced", "advised",
    "aligned", "allocated", "analyzed", "analysed", "applied", "architected", "assessed",
    "assisted", "audited", "authored", "automated", "balanced", "benchmarked", "built",
    "calibrated", "captured", "centralized", "championed", "coached", "collaborated",
    "collected", "communicated", "compiled", "completed", "composed", "conceptualized",
    "conducted", "configured", "consolidated", "constructed", "consulted", "converted",
    "coordinated", "counseled", "created", "cultivated", "customized", "cut", "decreased",
    "defined", "delivered", "deployed", "designed", "detected", "determined", "developed",
    "devised", "diagnosed", "directed", "discovered", "documented", "doubled", "drafted",
    "drove", "earned", "edited", "educated", "elevated", "eliminated", "enabled",
    "engineered", "enhanced", "ensured", "established", "evaluated", "examined", "executed",
    "expanded", "expedited", "facilitated", "filed", "forecasted", "formulated", "fostered",
    "founded", "generated", "grew", "guided", "handled", "headed", "identified", "implemented",
    "improved", "increased", "influenced", "initiated", "innovated", "inspected", "installed",
    "instituted", "instructed", "integrated", "interpreted", "interviewed", "introduced",
    "investigated", "launched", "led", "leveraged", "maintained", "managed", "mapped",
    "maximized", "mentored", "migrated", "minimized", "modeled", "modernized", "monitored",
    "motivated", "negotiated", "nurtured", "observed", "obtained", "onboarded", "operated",
    "optimized", "orchestrated", "organized", "oversaw", "partnered", "performed", "piloted",
    "pioneered", "planned", "prepared", "presented", "prioritized", "processed", "procured",
    "produced", "programmed", "projected", "promoted", "proposed", "protected", "provided",
    "published", "quantified", "ran", "realized", "reconciled", "recruited", "reduced",
    "refined", "reengineered", "reorganized", "reported", "researched", "resolved", "restored",
    "restructured", "revamped", "reviewed", "revised", "saved", "scaled", "scheduled",
    "screened", "secured", "selected", "served", "shaped", "simplified", "simulated",
    "solved", "sourced", "spearheaded", "standardized", "started", "steered", "streamlined",
    "strengthened", "structured", "studied", "submitted", "supervised", "supported",
    "surpassed", "sustained", "synthesized", "systematized", "tailored", "taught", "tested",
    "tracked", "trained", "transformed", "translated", "triaged", "troubleshot", "unified",
    "upgraded", "validated", "verified", "won", "wrote",
}

WEAK_LEAD_INS: list[tuple[str, str]] = [
    (r"^(?:used|utilized)\s+", "Leveraged "),
    (r"^(?:was |were )?responsible for (?:the )?", "Owned "),
    (r"^duties included ", ""),
    (r"^worked (?:on|with) ", "Contributed to "),
    (r"^helped (?:to )?(?:with )?", "Supported "),
    (r"^assisted (?:in|with) ", "Supported "),
    (r"^tasked with ", "Owned "),
    (r"^in charge of ", "Owned "),
    (r"^involved in ", "Contributed to "),
    (r"^participated in ", "Contributed to "),
]


# ---------------------------------------------------------------------- #
# Metric detection (deterministic quantification checks)
# ---------------------------------------------------------------------- #
_METRIC_NOUNS = (
    r"(?:%|percent|x\b|members?|engineers?|people|employees?|staff|associates?|nurses?|teachers?|"
    r"students?|patients?|clients?|customers?|users?|accounts?|projects?|programs?|test cases?|tests?|"
    r"scenarios?|defects?|bugs?|tickets?|calls?|orders?|invoices?|transactions?|records?|claims?|"
    r"vehicles?|units?|hours?|days?|weeks?|months?|years?|million|billion|thousand|locations?|sites?|"
    r"stores?|suppliers?|vendors?|features?|releases?|requirements?|reports?|dashboards?|courses?|"
    r"classes?|beds?|rooms?|percent|bps|points?|cases?|shipments?|deliveries?|campaigns?|leads?|"
    r"test benches?|bench(?:es)?|workflows?|procedures?|sops?|policies|policy|audits?|sessions?|meetings?|hires?|"
    r"new hires?|volunteers?|participants?|members?|stores?|branches?|departments?|regions?|countries?)"
)
_METRIC_RE = re.compile(
    r"(?:\$\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:k|m|b|million|billion|thousand))?"
    r"|(?<![\w-])\d[\d,]*(?:\.\d+)?\+?\s*(?:%|percent|x\b)"
    r"|(?<![\w-])\d[\d,]*(?:\.\d+)?\+?[\s-]+(?:\w[\w/&+-]*\s+){0,4}" + _METRIC_NOUNS + r"\b)",
    re.IGNORECASE,
)


def extract_metrics(text: str) -> list[str]:
    """Return measurable expressions found in a piece of text."""
    if not text:
        return []
    seen: list[str] = []
    for m in _METRIC_RE.finditer(text):
        value = re.sub(r"\s+", " ", m.group(0)).strip(" ,;")
        if value and value.lower() not in {s.lower() for s in seen}:
            seen.append(value)
    return seen


def has_metric(text: str) -> bool:
    return bool(extract_metrics(text))


def starts_with_action_verb(text: str) -> bool:
    words = re.findall(r"[A-Za-z]+", text or "")
    if not words:
        return False
    return words[0].lower() in STRONG_ACTION_VERBS


# ---------------------------------------------------------------------- #
# Curated learning resources & project ideas (static domain knowledge)
# ---------------------------------------------------------------------- #
GENERAL_RESOURCES: list[dict] = [
    {"title": "MIT OpenCourseWare course search", "provider": "MIT OpenCourseWare", "url": "https://ocw.mit.edu/search/", "cost": "Free", "note": "University-level courses across engineering, science, management and humanities."},
    {"title": "OpenLearn free courses", "provider": "The Open University", "url": "https://www.open.edu/openlearn/", "cost": "Free", "note": "Short structured courses with statements of participation across many fields."},
]

FAMILY_RESOURCES: dict[str, list[dict]] = {
    "validation_testing": [
        {"title": "ISTQB Certified Tester Foundation Level", "provider": "ISTQB", "url": "https://www.istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/", "cost": "Paid exam; free syllabus", "note": "Vendor-neutral testing vocabulary and certification."},
        {"title": "Playwright documentation", "provider": "Microsoft", "url": "https://playwright.dev/docs/intro", "cost": "Free", "note": "Hands-on browser test automation."},
    ],
    "software_development": [
        {"title": "Python Tutorial", "provider": "Python Software Foundation", "url": "https://docs.python.org/3/tutorial/", "cost": "Free", "note": "Official language tutorial."},
        {"title": "freeCodeCamp curriculum", "provider": "freeCodeCamp", "url": "https://www.freecodecamp.org/learn/", "cost": "Free", "note": "Project-based web and programming certifications."},
    ],
    "data_analysis": [
        {"title": "Kaggle Learn", "provider": "Kaggle", "url": "https://www.kaggle.com/learn", "cost": "Free", "note": "Short hands-on courses in Python, pandas, SQL and data visualization."},
        {"title": "SQLBolt interactive lessons", "provider": "SQLBolt", "url": "https://sqlbolt.com/", "cost": "Free", "note": "Interactive SQL fundamentals."},
    ],
    "data_engineering": [
        {"title": "dbt Learn", "provider": "dbt Labs", "url": "https://learn.getdbt.com/", "cost": "Free courses", "note": "Analytics engineering and data transformation."},
        {"title": "SQLBolt interactive lessons", "provider": "SQLBolt", "url": "https://sqlbolt.com/", "cost": "Free", "note": "SQL foundations used in every data role."},
    ],
    "ai_ml": [
        {"title": "Practical Deep Learning for Coders", "provider": "fast.ai", "url": "https://course.fast.ai/", "cost": "Free", "note": "Project-first deep learning course."},
        {"title": "Hugging Face LLM Course", "provider": "Hugging Face", "url": "https://huggingface.co/learn/llm-course", "cost": "Free", "note": "Transformers, fine-tuning and agents."},
        {"title": "Machine Learning Crash Course", "provider": "Google", "url": "https://developers.google.com/machine-learning/crash-course", "cost": "Free", "note": "Core ML concepts with exercises."},
    ],
    "cloud_devops": [
        {"title": "Microsoft Learn", "provider": "Microsoft", "url": "https://learn.microsoft.com/training/", "cost": "Free learning paths", "note": "Azure, DevOps and cloud fundamentals."},
        {"title": "AWS Skill Builder", "provider": "Amazon Web Services", "url": "https://skillbuilder.aws/", "cost": "Free tier + paid", "note": "Cloud practitioner and architect learning paths."},
        {"title": "Docker getting started", "provider": "Docker", "url": "https://docs.docker.com/get-started/", "cost": "Free", "note": "Containers from first principles."},
    ],
    "cybersecurity": [
        {"title": "TryHackMe", "provider": "TryHackMe", "url": "https://tryhackme.com/", "cost": "Free tier + paid", "note": "Hands-on labs for defensive and offensive security."},
        {"title": "OWASP Web Security Testing Guide", "provider": "OWASP", "url": "https://owasp.org/www-project-web-security-testing-guide/", "cost": "Free", "note": "Reference methodology for web application security."},
        {"title": "NIST NICE Framework", "provider": "NIST", "url": "https://www.nist.gov/nice/niche-framework", "cost": "Free", "note": "Cybersecurity workforce roles and task knowledge areas."},
    ],
    "project_leadership": [
        {"title": "Google Project Management certificate", "provider": "Coursera / Google", "url": "https://www.coursera.org/professional-certificates/google-project-management", "cost": "Paid subscription", "note": "Structured project management foundations."},
        {"title": "Scrum Guide", "provider": "Scrum.org / Scrum Alliance", "url": "https://scrumguides.org/", "cost": "Free", "note": "Definitive Scrum reference."},
    ],
    "quality_compliance": [
        {"title": "ASQ quality resources", "provider": "American Society for Quality", "url": "https://asq.org/quality-resources", "cost": "Free resources", "note": "Quality tools, standards and certification overviews."},
        {"title": "Six Sigma introduction", "provider": "ASQ", "url": "https://asq.org/quality-resources/six-sigma", "cost": "Free", "note": "DMAIC and belt certification overview."},
    ],
    "manufacturing": [
        {"title": "Lean Enterprise Institute lean resources", "provider": "Lean Enterprise Institute", "url": "https://www.lean.org/lexicon/", "cost": "Free glossary", "note": "Lean manufacturing concepts and vocabulary."},
        {"title": "SME manufacturing fundamentals", "provider": "Society of Manufacturing Engineers", "url": "https://www.sme.org/training/", "cost": "Mixed", "note": "Manufacturing process and certification training."},
    ],
    "supply_chain": [
        {"title": "APICS / ASCM supply chain resources", "provider": "ASCM", "url": "https://www.ascm.org/", "cost": "Mixed", "note": "Supply chain certificates and body of knowledge."},
        {"title": "MIT OpenCourseWare supply chain courses", "provider": "MIT OpenCourseWare", "url": "https://ocw.mit.edu/search/?q=supply+chain", "cost": "Free", "note": "University courses on logistics and supply chain."},
    ],
    "finance_accounting": [
        {"title": "IFRS Foundation educational resources", "provider": "IFRS Foundation", "url": "https://www.ifrs.org/issued-standards/", "cost": "Free", "note": "Accounting standards reference."},
        {"title": "CFA Institute Investment Foundations", "provider": "CFA Institute", "url": "https://www.cfainstitute.org/programs/investment-foundations", "cost": "Paid", "note": "Finance and investment fundamentals."},
        {"title": "Excel training and tutorials", "provider": "Microsoft", "url": "https://support.microsoft.com/excel", "cost": "Free", "note": "Spreadsheet skills central to accounting work."},
    ],
    "healthcare_clinical": [
        {"title": "Open RN textbooks", "provider": "Open RN / WI Technical Colleges", "url": "https://wtcs.pressbooks.pub/openrn/", "cost": "Free", "note": "Open educational resources for nursing practice."},
        {"title": "CMS quality and safety resources", "provider": "Centers for Medicare & Medicaid Services", "url": "https://www.cms.gov/medicare/quality", "cost": "Free", "note": "Quality measures and regulatory context."},
    ],
    "healthcare_ops": [
        {"title": "IHI Open School", "provider": "Institute for Healthcare Improvement", "url": "https://www.ihi.org/learn/", "cost": "Free for students; mixed", "note": "Quality improvement and patient safety courses."},
        {"title": "CMS quality and safety resources", "provider": "Centers for Medicare & Medicaid Services", "url": "https://www.cms.gov/medicare/quality", "cost": "Free", "note": "Quality measures and regulatory context."},
    ],
    "marketing": [
        {"title": "Google Skillshop", "provider": "Google", "url": "https://skillshop.withgoogle.com/", "cost": "Free", "note": "Analytics, ads and digital marketing certifications."},
        {"title": "HubSpot Academy", "provider": "HubSpot", "url": "https://academy.hubspot.com/", "cost": "Free", "note": "Inbound marketing, content and email certifications."},
    ],
    "product": [
        {"title": "SVPG product management articles", "provider": "Silicon Valley Product Group", "url": "https://www.svpg.com/articles/", "cost": "Free", "note": "Product discovery and delivery practices."},
        {"title": "Reforge / Reforge-style product essays", "provider": "Reforge", "url": "https://www.reforge.com/blog", "cost": "Free articles", "note": "Product strategy and growth writing."},
    ],
    "design_ux": [
        {"title": "Nielsen Norman Group UX articles", "provider": "Nielsen Norman Group", "url": "https://www.nngroup.com/articles/", "cost": "Free articles", "note": "Research-based UX guidance."},
        {"title": "Figma Learn", "provider": "Figma", "url": "https://help.figma.com/hc/en-us/categories/360002051613", "cost": "Free", "note": "Hands-on interface design and prototyping."},
    ],
    "education": [
        {"title": "Edutopia", "provider": "George Lucas Educational Foundation", "url": "https://www.edutopia.org/", "cost": "Free", "note": "Evidence-based teaching strategies."},
        {"title": "MIT OpenCourseWare", "provider": "MIT", "url": "https://ocw.mit.edu/search/", "cost": "Free", "note": "Subject-matter depth for curriculum design."},
    ],
    "hr": [
        {"title": "SHRM resources", "provider": "Society for Human Resource Management", "url": "https://www.shrm.org/", "cost": "Mixed", "note": "HR body of knowledge and certification overview (SHRM-CP/SCP)."},
        {"title": "LinkedIn Learning HR courses", "provider": "LinkedIn Learning", "url": "https://www.linkedin.com/learning/topics/human-resources", "cost": "Paid subscription", "note": "Practical HR operations training."},
    ],
    "business_analysis": [
        {"title": "IIBA business analysis resources", "provider": "International Institute of Business Analysis", "url": "https://www.iiba.org/", "cost": "Mixed", "note": "BABOK guide and ECBA/CCBA/CBAP certification paths."},
        {"title": "MIT OpenCourseWare management courses", "provider": "MIT OpenCourseWare", "url": "https://ocw.mit.edu/search/?q=management", "cost": "Free", "note": "Strategy and operations courses."},
    ],
    "sales": [
        {"title": "HubSpot Academy sales courses", "provider": "HubSpot", "url": "https://academy.hubspot.com/", "cost": "Free", "note": "Sales process and CRM certifications."},
    ],
    "customer": [
        {"title": "HubSpot Academy customer service courses", "provider": "HubSpot", "url": "https://academy.hubspot.com/", "cost": "Free", "note": "Customer service and support training."},
    ],
}

SKILL_RESOURCES: dict[str, list[dict]] = {
    "Python": [
        {"title": "Python Tutorial (official)", "provider": "Python Software Foundation", "url": "https://docs.python.org/3/tutorial/", "cost": "Free", "note": "Start here for syntax and standard library."},
        {"title": "Automate the Boring Stuff with Python", "provider": "Al Sweigart", "url": "https://automatetheboringstuff.com/", "cost": "Free online book", "note": "Practical automation projects for non-programmers."},
    ],
    "SQL": [
        {"title": "SQLBolt", "provider": "SQLBolt", "url": "https://sqlbolt.com/", "cost": "Free", "note": "Interactive SQL exercises."},
        {"title": "PostgreSQL Tutorial", "provider": "PostgreSQL Global Development Group", "url": "https://www.postgresql.org/docs/current/tutorial.html", "cost": "Free", "note": "Official database tutorial."},
    ],
    "Machine Learning": [
        {"title": "Machine Learning Crash Course", "provider": "Google", "url": "https://developers.google.com/machine-learning/crash-course", "cost": "Free", "note": "Core ML concepts with hands-on exercises."},
    ],
    "Generative AI & LLMs": [
        {"title": "Hugging Face LLM Course", "provider": "Hugging Face", "url": "https://huggingface.co/learn/llm-course", "cost": "Free", "note": "LLM fundamentals through deployment."},
        {"title": "Generative AI for Beginners", "provider": "Microsoft", "url": "https://microsoft.github.io/generative-ai-for-beginners/", "cost": "Free", "note": "24-lesson introduction to building generative AI applications."},
    ],
    "Cloud Computing": [
        {"title": "AWS Cloud Practitioner Essentials", "provider": "AWS Skill Builder", "url": "https://skillbuilder.aws/", "cost": "Free tier", "note": "Cloud fundamentals and certification prep."},
    ],
    "Cybersecurity": [
        {"title": "TryHackMe pre-security path", "provider": "TryHackMe", "url": "https://tryhackme.com/path/outline/presecurity", "cost": "Free", "note": "Entry-level hands-on security foundations."},
    ],
    "Project Management": [
        {"title": "Google Project Management certificate", "provider": "Coursera / Google", "url": "https://www.coursera.org/professional-certificates/google-project-management", "cost": "Paid subscription", "note": "Job-ready project management foundations."},
        {"title": "PMI certification overview", "provider": "Project Management Institute", "url": "https://www.pmi.org/certifications", "cost": "Paid exams", "note": "CAPM and PMP certification pathways."},
    ],
    "Data Analysis": [
        {"title": "Kaggle Learn: Pandas", "provider": "Kaggle", "url": "https://www.kaggle.com/learn/pandas", "cost": "Free", "note": "Hands-on data manipulation."},
    ],
    "Quality Assurance": [
        {"title": "ASQ quality resources", "provider": "ASQ", "url": "https://asq.org/quality-resources", "cost": "Free", "note": "Core quality tools and standards."},
    ],
    "Functional Safety": [
        {"title": "ISO 26262 overview (ISO)", "provider": "ISO", "url": "https://www.iso.org/standard/68383.html", "cost": "Paid standard; free overview", "note": "Road vehicles functional safety standard reference."},
    ],
    "Account Reconciliation": [
        {"title": "IFRS Foundation educational resources", "provider": "IFRS Foundation", "url": "https://www.ifrs.org/issued-standards/", "cost": "Free", "note": "Accounting standards underpinning reconciliation work."},
    ],
    "Patient Care": [
        {"title": "Open RN nursing textbooks", "provider": "Open RN", "url": "https://wtcs.pressbooks.pub/openrn/", "cost": "Free", "note": "Evidence-based nursing practice."},
    ],
    "Classroom Instruction": [
        {"title": "Edutopia teaching strategies", "provider": "Edutopia", "url": "https://www.edutopia.org/", "cost": "Free", "note": "Practical, research-backed classroom practice."},
    ],
    "Digital Marketing": [
        {"title": "Google Skillshop", "provider": "Google", "url": "https://skillshop.withgoogle.com/", "cost": "Free", "note": "Digital marketing and analytics certifications."},
    ],
}

PROJECT_IDEAS: dict[str, list[dict]] = {
    "validation_testing": [
        {"title": "Public-project test automation & coverage report", "description": "Choose an open-source web app or simulator, build an automated regression suite for its most critical workflows, and publish a coverage and defect report.", "why": "Shows test design, automation and evidence-based reporting in a portable way."},
        {"title": "Requirements-to-test traceability demo", "description": "Take a public requirements or user-story set, derive test scenarios, and produce a traceability matrix plus a short risk-based test strategy.", "why": "Demonstrates traceability and test strategy without needing proprietary systems."},
    ],
    "data_analysis": [
        {"title": "End-to-end public dataset analysis", "description": "Pick a public dataset from your target industry, clean it with SQL or spreadsheets, analyze trends, and publish a one-page dashboard with recommendations.", "why": "Turns domain knowledge into visible analytical impact."},
    ],
    "data_engineering": [
        {"title": "Automated ELT pipeline on a public data source", "description": "Build a small pipeline that ingests a public API dataset, loads it into SQLite or Postgres, transforms it with SQL/dbt, and documents data quality checks.", "why": "Proves pipeline design and data reliability thinking."},
    ],
    "ai_ml": [
        {"title": "Evidence-grounded LLM workflow", "description": "Build a small retrieval-augmented assistant over public documents with evaluation prompts and guardrails; write up where it fails.", "why": "Shows practical generative AI and evaluation skills with honest limitations."},
        {"title": "Tabular prediction model with model card", "description": "Train, evaluate and document a model on a public dataset; explain features, limitations and how you would monitor it.", "why": "Demonstrates the full modeling lifecycle, not just model fitting."},
    ],
    "cloud_devops": [
        {"title": "CI/CD pipeline with infrastructure as code", "description": "Containerize a small open-source app, add automated tests and a CI/CD pipeline, and deploy it with infrastructure-as-code and monitoring.", "why": "Evidence of reproducible delivery and operational thinking."},
    ],
    "cybersecurity": [
        {"title": "Home-lab vulnerability assessment report", "description": "Assess an intentionally vulnerable public lab, document findings by risk, and write remediation guidance mapped to a recognized framework (e.g., OWASP Top 10, NIST CSF).", "why": "Shows structured risk communication and hands-on controls testing."},
    ],
    "software_development": [
        {"title": "Portfolio application with tests and documentation", "description": "Build a small application solving a problem in your target field, with tests, a README, and a short architecture note.", "why": "Provides concrete, reviewable evidence of software delivery."},
    ],
    "project_leadership": [
        {"title": "Volunteer project delivery case study", "description": "Lead a small community, nonprofit or open-source initiative; document scope, timeline, risks, stakeholder updates and outcomes in a one-page case study.", "why": "Creates real leadership evidence with measurable outcomes."},
    ],
    "finance_accounting": [
        {"title": "Month-end close simulation workbook", "description": "Build a reconciliation and close checklist workbook for a fictional company, including journal entries, variance analysis and a short close calendar.", "why": "Shows close discipline and analytical review in a reviewable artifact."},
        {"title": "Financial analysis of a public company", "description": "Analyze a public company's filings: build a ratio dashboard, forecast drivers and a one-page investment or management memo.", "why": "Demonstrates financial storytelling backed by real data."},
    ],
    "healthcare_clinical": [
        {"title": "Patient-education resource project", "description": "Develop a plain-language education handout and teach-back checklist for a condition in your target care setting, reviewed against a public clinical guideline.", "why": "Shows clinical communication, evidence use and patient-centered thinking."},
    ],
    "healthcare_ops": [
        {"title": "Quality improvement (PDSA) case study", "description": "Document a small process-improvement cycle for a clinic or hospital workflow: baseline metric, intervention, remeasurement and lessons learned (use de-identified or fictional data).", "why": "Aligns with how healthcare employers evaluate improvement capability."},
    ],
    "manufacturing": [
        {"title": "Lean process improvement case study", "description": "Map a fictional or real (non-confidential) process, identify waste, propose a future-state value stream, and estimate the impact of your changes.", "why": "Demonstrates structured lean thinking with quantified reasoning."},
    ],
    "supply_chain": [
        {"title": "Inventory and demand planning model", "description": "Build a spreadsheet model for a fictional product line: demand forecast, safety stock, reorder points and a supplier scorecard.", "why": "Shows planning judgment and spreadsheet modeling relevant to operations roles."},
    ],
    "marketing": [
        {"title": "Campaign analytics case study", "description": "Plan a small multi-channel campaign for a real local business or public dataset, define KPIs, and build the measurement dashboard and test plan.", "why": "Connects creative marketing to measurable business outcomes."},
    ],
    "product": [
        {"title": "Product discovery brief", "description": "Choose a public product problem, run 3–5 user interviews, synthesize insights into personas and opportunity areas, and write a PRD with success metrics.", "why": "Shows discovery, prioritization and outcome-focused product thinking."},
    ],
    "design_ux": [
        {"title": "Usability study and redesign", "description": "Run a small usability test on a public website, summarize findings by severity, and prototype a redesign in Figma with before/after metrics.", "why": "Evidence of research-driven design decisions."},
    ],
    "education": [
        {"title": "Mini unit plan with assessment data", "description": "Design a 3-lesson unit with objectives, differentiated activities, formative checks and a sample rubric; include a reflection on how you would use student data.", "why": "Shows curriculum design and assessment literacy in a compact portfolio piece."},
    ],
    "hr": [
        {"title": "Structured interview kit", "description": "Build a role scorecard, competency-based interview guide, scoring rubric and candidate-experience checklist for a fictional role.", "why": "Demonstrates structured, fair hiring practices and process design."},
    ],
    "business_analysis": [
        {"title": "Process mapping and requirements pack", "description": "Map a public or fictional business process, identify pain points, and write a concise BRD with user stories, acceptance criteria and a to-be process map.", "why": "Shows end-to-end business analysis deliverables."},
    ],
    "operations_improvement": [
        {"title": "Operations improvement case study", "description": "Analyze a real or fictional operation, quantify the bottleneck, and propose a prioritized improvement plan with success metrics.", "why": "Proves operational diagnosis and prioritization skills."},
    ],
    "communication": [
        {"title": "Executive communication portfolio", "description": "Create a short presentation and one-page brief translating a complex topic into a recommendation for senior leaders.", "why": "Makes communication and judgment visible to hiring managers."},
    ],
}


def resources_for_skill(skill_name: str, max_items: int = 2) -> list[dict]:
    items: list[dict] = []
    items.extend(SKILL_RESOURCES.get(skill_name, []))
    sdef = SKILLS.get(skill_name)
    if sdef:
        items.extend(FAMILY_RESOURCES.get(sdef.family, []))
        for rel in sdef.related:
            if len(items) >= max_items:
                break
            for res in SKILL_RESOURCES.get(rel, []):
                if all(r["url"] != res["url"] for r in items):
                    items.append(res)
    if not items:
        items = list(GENERAL_RESOURCES)
    dedup: list[dict] = []
    for item in items:
        if all(d["url"] != item["url"] for d in dedup):
            dedup.append(item)
    return dedup[:max_items]


def project_ideas_for_skill(skill_name: str) -> list[dict]:
    sdef = SKILLS.get(skill_name)
    if sdef is None:
        return []
    ideas = list(PROJECT_IDEAS.get(sdef.family, []))
    for rel in sdef.related:
        rdef = SKILLS.get(rel)
        if rdef and rdef.family != sdef.family:
            for idea in PROJECT_IDEAS.get(rdef.family, []):
                if all(i["title"] != idea["title"] for i in ideas):
                    ideas.append(idea)
    return ideas[:2]
