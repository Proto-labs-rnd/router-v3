"""Benchmark test cases for Router V3.

Each tuple is (query, expected_route).
"""

BENCHMARK_CASES = [
    # Monitoring
    ("Check monitoring dashboard", "monitoring"),
    ("Surveille les services", "monitoring"),
    ("Grafana alerts not working", "monitoring"),
    ("Show me the metrics", "monitoring"),
    ("Alertes de monitoring", "monitoring"),
    # Security
    ("Security alert: suspicious activity", "security_alert"),
    ("Vérifie le firewall", "security_alert"),
    ("SSL certificate expired", "security_alert"),
    ("Trivy scan found vulnerabilities", "security_alert"),
    ("Sécurise le serveur", "security_alert"),
    # Dev
    ("Debug the API endpoint", "dev_request"),
    ("Fix the bug in handler", "dev_request"),
    ("Write a new script", "dev_request"),
    ("Code review needed", "dev_request"),
    ("Développe une nouvelle feature", "dev_request"),
    # Ops
    ("Deploy the new stack", "ops_request"),
    ("Redémarre le container", "ops_request"),
    ("Backup the database", "ops_request"),
    ("Déploie monitoring sur cortex", "ops_request"),
    ("Installe le nouveau service", "ops_request"),
    ("Configure le reverse proxy", "ops_request"),
    # Research
    ("Research best practices for Docker", "research_query"),
    ("How to setup WireGuard VPN", "research_query"),
    ("Explain the architecture", "research_query"),
    ("Compare Ollama vs vLLM", "research_query"),
    ("Veille technologique", "research_query"),
    # Experiment
    ("Test the new embedding approach", "experiment_request"),
    ("Benchmark the model performance", "experiment_request"),
    ("Try the prototype", "experiment_request"),
    ("Expérimente avec nomic-embed", "experiment_request"),
    ("Validate the POC", "experiment_request"),
    # Infrastructure
    ("Server CPU usage too high", "infrastructure_health"),
    ("Network latency issues", "infrastructure_health"),
    ("Disk space running low", "infrastructure_health"),
    ("Docker container status check", "infrastructure_health"),
    ("RPi temperature monitoring", "infrastructure_health"),
    # Agent Communication
    ("Route this message to Tachikoma", "agent_communication"),
    ("Send message via bus", "agent_communication"),
    ("Agent mesh communication", "agent_communication"),
    ("Broadcast to all agents", "agent_communication"),
    ("Dispatch handler for route", "agent_communication"),
]

# Edge cases that V2 got wrong — used for regression testing
EDGE_CASES = [
    ("installe monitoring", "ops_request"),
    ("déploie security", "ops_request"),
    ("configure le firewall", "ops_request"),
    ("sécurise le serveur docker", "security_alert"),
    ("redémarre le service monitoring", "ops_request"),
]
