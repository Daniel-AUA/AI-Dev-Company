#!/usr/bin/env python3
"""
🤖 AI Development Company
Multi-agent software development team powered by CrewAI, Discord en GitHub.

Agents:
- CEO: Strategische beslissingen (Claude)
- Project Manager: Planning en coördinatie
- Backend Developer: Code schrijven
- Frontend Developer: UI/UX
- QA Tester: Testing en bugs (Claude)
- Security Expert: Security audits
- DevOps Engineer: Deployment en docs
- Quality Checker: Finale controle
- Fixer: Problemen oplossen

Features:
- Discord integratie voor real-time updates
- GitHub integratie voor version control
- Team collaboration en discussies
- Memory voor projecten
- Web search via DuckDuckGo
"""

import discord
from discord.ext import commands
import asyncio
import os
import shutil
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from crewai import LLM
import subprocess
from crewai.tools import BaseTool
from threading import Thread
import queue
from datetime import datetime
import json
from duckduckgo_search import DDGS
from github import Github, GithubException

# === CONFIGURATIE ===
load_dotenv()

DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
GITHUB_TOKEN = os.getenv('GITHUB_TOKEN')
GITHUB_USERNAME = os.getenv('GITHUB_USERNAME')

PROJECT_DIR = "/home/danielau/crewai-project"
WORKSPACE = f"{PROJECT_DIR}/workspace"
MEMORY_DIR = f"{PROJECT_DIR}/memory"

os.makedirs(WORKSPACE, exist_ok=True)
os.makedirs(MEMORY_DIR, exist_ok=True)

# === DISCORD SETUP ===
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
bot = commands.Bot(command_prefix='!', intents=intents)

message_queue = queue.Queue()
channels = {}

# === GITHUB SETUP ===
gh = Github(GITHUB_TOKEN) if GITHUB_TOKEN else None

# === LLM SETUP ===
llm_claude = None
if ANTHROPIC_API_KEY:
    try:
        llm_claude = LLM(
            model="anthropic/claude-sonnet-4-20250514",
            api_key=ANTHROPIC_API_KEY,
            timeout=3600
        )
    except Exception as e:
        print(f"⚠️ Claude setup failed: {e}")

llm_qwen = LLM(
    model="ollama/qwen-turbo",
    base_url="http://localhost:11434",
    timeout=3600
)

llm_smart = llm_claude if llm_claude else llm_qwen

# === BASIS TOOLS ===

class TerminalTool(BaseTool):
    name: str = "Terminal"
    description: str = "Voer bash commando's uit in de workspace."
    
    def _run(self, command: str) -> str:
        try:
            result = subprocess.run(
                command, shell=True, capture_output=True, 
                text=True, timeout=120, cwd=WORKSPACE
            )
            output = result.stdout + result.stderr
            return output.strip() if output.strip() else "✓ Uitgevoerd"
        except subprocess.TimeoutExpired:
            return "❌ Timeout"
        except Exception as e:
            return f"❌ Error: {e}"


class WriteFileTool(BaseTool):
    name: str = "WriteFile"
    description: str = """Schrijf naar een bestand.
    
FORMAT: bestandsnaam|||inhoud

VOORBEELD:
calculator.py|||#!/usr/bin/env python3
def main():
    print("Hello")

if __name__ == "__main__":
    main()

REGELS:
- Altijd complete, werkende code
- Python: altijd main() en if __name__ == "__main__"
- Maak interactieve programma's
"""
    
    def _run(self, input_data: str) -> str:
        try:
            if '|||' not in input_data:
                return "❌ Gebruik: bestandsnaam|||inhoud"
            
            parts = input_data.split('|||', 1)
            filename = os.path.basename(parts[0].strip())
            content = parts[1] if len(parts) > 1 else ""
            
            if not content.strip():
                return "❌ Inhoud mag niet leeg zijn"
            
            filepath = os.path.join(WORKSPACE, filename)
            with open(filepath, 'w') as f:
                f.write(content)
            
            size = os.path.getsize(filepath)
            return f"✅ {filename} ({size} bytes)" if size > 0 else f"❌ {filename} is leeg"
        except Exception as e:
            return f"❌ Error: {e}"


class ReadFileTool(BaseTool):
    name: str = "ReadFile"
    description: str = "Lees een bestand uit de workspace."
    
    def _run(self, filename: str) -> str:
        try:
            filename = os.path.basename(filename.strip())
            filepath = os.path.join(WORKSPACE, filename)
            
            if not os.path.exists(filepath):
                return f"❌ {filename} niet gevonden"
            
            with open(filepath, 'r') as f:
                content = f.read()
            
            if not content:
                return f"⚠️ {filename} is LEEG"
            
            return f"📄 {filename}:\n\n{content}"
        except Exception as e:
            return f"❌ Error: {e}"


class ListFilesTool(BaseTool):
    name: str = "ListFiles"
    description: str = "Toon alle bestanden in de workspace."
    
    def _run(self, _: str = "") -> str:
        try:
            items = []
            for item in os.listdir(WORKSPACE):
                path = os.path.join(WORKSPACE, item)
                if os.path.isfile(path):
                    size = os.path.getsize(path)
                    status = "✅" if size > 0 else "❌"
                    items.append(f"{status} {item} ({size}b)")
                else:
                    items.append(f"📁 {item}/")
            
            return "📂 Workspace:\n" + "\n".join(items) if items else "📂 Workspace is leeg"
        except Exception as e:
            return f"❌ Error: {e}"


class VerifyFilesTool(BaseTool):
    name: str = "VerifyFiles"
    description: str = "Controleer of alle bestanden correct zijn (niet leeg)."
    
    def _run(self, _: str = "") -> str:
        try:
            results = []
            has_errors = False
            
            for item in os.listdir(WORKSPACE):
                path = os.path.join(WORKSPACE, item)
                if os.path.isfile(path):
                    size = os.path.getsize(path)
                    if size == 0:
                        results.append(f"❌ {item} is LEEG")
                        has_errors = True
                    else:
                        results.append(f"✅ {item} ({size}b)")
            
            if not results:
                return "❌ Geen bestanden gevonden"
            
            status = "❌ FOUTEN GEVONDEN" if has_errors else "✅ ALLES OK"
            return f"{status}\n" + "\n".join(results)
        except Exception as e:
            return f"❌ Error: {e}"


class ProjectMemoryTool(BaseTool):
    name: str = "Memory"
    description: str = """Project geheugen.
    
GEBRUIK:
- Opslaan: save|sleutel|waarde
- Laden: load|sleutel
- Lijst: list
"""
    
    def _run(self, action: str) -> str:
        memory_file = os.path.join(MEMORY_DIR, "memory.json")
        
        try:
            # Laad bestaande memory
            if os.path.exists(memory_file):
                with open(memory_file, 'r') as f:
                    memory = json.load(f)
            else:
                memory = {}
            
            parts = action.split('|')
            cmd = parts[0].strip().lower()
            
            if cmd == 'save' and len(parts) >= 3:
                key = parts[1].strip()
                value = '|'.join(parts[2:]).strip()
                memory[key] = {
                    'value': value,
                    'time': datetime.now().isoformat()
                }
                with open(memory_file, 'w') as f:
                    json.dump(memory, f, indent=2)
                return f"💾 Opgeslagen: {key}"
            
            elif cmd == 'load' and len(parts) >= 2:
                key = parts[1].strip()
                if key in memory:
                    return f"📖 {key}: {memory[key]['value']}"
                return f"❌ Niet gevonden: {key}"
            
            elif cmd == 'list':
                if memory:
                    keys = ", ".join(memory.keys())
                    return f"📋 Keys: {keys}"
                return "📋 Geheugen is leeg"
            
            return "❌ Gebruik: save|key|value, load|key, of list"
        except Exception as e:
            return f"❌ Error: {e}"


class WebSearchTool(BaseTool):
    name: str = "WebSearch"
    description: str = "Zoek op internet via DuckDuckGo."
    
    def _run(self, query: str) -> str:
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query.strip(), max_results=3))
            
            if not results:
                return f"🔍 Geen resultaten voor: {query}"
            
            output = f"🔍 Resultaten voor '{query}':\n\n"
            for i, r in enumerate(results, 1):
                output += f"{i}. {r['title']}\n   {r['body'][:100]}...\n\n"
            return output
        except Exception as e:
            return f"❌ Search error: {e}"


class DiscordTool(BaseTool):
    name: str = "Discord"
    description: str = """Stuur berichten naar Discord.

GEBRUIK:
- Bericht: kanaal|bericht
- Vraag: ask|collega|vraag
- Antwoord: reply|collega|antwoord

KANALEN: ceo, planning, backend, frontend, testing, security, devops, team, github, general
"""
    
    def _run(self, input_data: str) -> str:
        try:
            parts = input_data.split('|', 2)
            action = parts[0].strip().lower()
            
            if action == 'ask' and len(parts) >= 3:
                colleague = parts[1].strip().upper()
                question = parts[2].strip()
                message_queue.put({
                    "channel": "team",
                    "message": f"❓ **Vraag aan {colleague}:**\n{question}"
                })
                return f"✅ Vraag gesteld aan {colleague}"
            
            elif action == 'reply' and len(parts) >= 3:
                colleague = parts[1].strip().upper()
                answer = parts[2].strip()
                message_queue.put({
                    "channel": "team",
                    "message": f"💬 **Antwoord aan {colleague}:**\n{answer}"
                })
                return f"✅ Geantwoord aan {colleague}"
            
            else:
                channel = parts[0].strip()
                message = parts[1].strip() if len(parts) > 1 else ""
                if message:
                    message_queue.put({"channel": channel, "message": message})
                    return f"✅ Verzonden naar #{channel}"
                return "❌ Geen bericht opgegeven"
        except Exception as e:
            return f"❌ Error: {e}"


class CollaborateTool(BaseTool):
    name: str = "Collaborate"
    description: str = """Start een team discussie.

FORMAT: onderwerp|standpunt|vraag

VOORBEELD: Error handling|Ik stel try/except voor|Wat denken jullie?
"""
    
    def _run(self, input_data: str) -> str:
        try:
            parts = input_data.split('|')
            topic = parts[0].strip() if len(parts) > 0 else "Discussie"
            opinion = parts[1].strip() if len(parts) > 1 else ""
            question = parts[2].strip() if len(parts) > 2 else "Feedback?"
            
            message_queue.put({
                "channel": "team",
                "message": f"🗣️ **DISCUSSIE: {topic}**\n\n💭 {opinion}\n\n❓ {question}"
            })
            return f"✅ Discussie gestart: {topic}"
        except Exception as e:
            return f"❌ Error: {e}"


class CodeReviewTool(BaseTool):
    name: str = "CodeReview"
    description: str = """Vraag een code review.

FORMAT: bestandsnaam|vraag

VOORBEELD: main.py|Is de error handling correct?
"""
    
    def _run(self, input_data: str) -> str:
        try:
            parts = input_data.split('|')
            filename = parts[0].strip()
            question = parts[1].strip() if len(parts) > 1 else "Review graag!"
            
            filepath = os.path.join(WORKSPACE, filename)
            code = ""
            if os.path.exists(filepath):
                with open(filepath, 'r') as f:
                    code = f.read()[:500]
                if len(code) == 500:
                    code += "\n..."
            else:
                code = "(bestand niet gevonden)"
            
            message_queue.put({
                "channel": "team",
                "message": f"📝 **CODE REVIEW: {filename}**\n```python\n{code}\n```\n❓ {question}"
            })
            return f"✅ Review gevraagd voor {filename}"
        except Exception as e:
            return f"❌ Error: {e}"


# === GITHUB TOOLS ===

class GitHubCreateRepoTool(BaseTool):
    name: str = "GitHubCreateRepo"
    description: str = """Maak een nieuwe GitHub repository.

FORMAT: naam|beschrijving|public/private

VOORBEELD: mijn-app|Een geweldige app|public
"""
    
    def _run(self, input_data: str) -> str:
        if not gh:
            return "❌ GitHub niet geconfigureerd"
        
        try:
            parts = input_data.split('|')
            name = parts[0].strip()
            description = parts[1].strip() if len(parts) > 1 else ""
            private = parts[2].strip().lower() == 'private' if len(parts) > 2 else False
            
            user = gh.get_user()
            repo = user.create_repo(
                name=name,
                description=description,
                private=private,
                auto_init=True
            )
            
            message_queue.put({
                "channel": "github",
                "message": f"📦 **Repository aangemaakt!**\n🔗 {repo.html_url}"
            })
            
            return f"✅ Repository '{name}' aangemaakt: {repo.html_url}"
        except GithubException as e:
            return f"❌ GitHub error: {e.data.get('message', str(e))}"
        except Exception as e:
            return f"❌ Error: {e}"


class GitHubPushFileTool(BaseTool):
    name: str = "GitHubPush"
    description: str = """Push een bestand naar GitHub.

FORMAT: repo|bestandsnaam|commit message

VOORBEELD: mijn-app|main.py|feat: Add main script
"""
    
    def _run(self, input_data: str) -> str:
        if not gh:
            return "❌ GitHub niet geconfigureerd"
        
        try:
            parts = input_data.split('|')
            if len(parts) < 3:
                return "❌ Gebruik: repo|bestand|commit message"
            
            repo_name = parts[0].strip()
            filename = parts[1].strip()
            commit_msg = parts[2].strip()
            
            filepath = os.path.join(WORKSPACE, filename)
            if not os.path.exists(filepath):
                return f"❌ Bestand niet gevonden: {filename}"
            
            with open(filepath, 'r') as f:
                content = f.read()
            
            if not content:
                return f"❌ Bestand is leeg: {filename}"
            
            user = gh.get_user()
            repo = user.get_repo(repo_name)
            
            try:
                existing = repo.get_contents(filename)
                repo.update_file(filename, commit_msg, content, existing.sha)
                action = "Updated"
            except:
                repo.create_file(filename, commit_msg, content)
                action = "Created"
            
            message_queue.put({
                "channel": "github",
                "message": f"⬆️ **{action}:** {filename} → {repo_name}"
            })
            
            return f"✅ {action} {filename} in {repo_name}"
        except Exception as e:
            return f"❌ Error: {e}"


class GitHubPushAllTool(BaseTool):
    name: str = "GitHubPushAll"
    description: str = """Push alle bestanden naar GitHub.

FORMAT: repo|commit message

VOORBEELD: mijn-app|feat: Initial commit
"""
    
    def _run(self, input_data: str) -> str:
        if not gh:
            return "❌ GitHub niet geconfigureerd"
        
        try:
            parts = input_data.split('|')
            repo_name = parts[0].strip()
            commit_msg = parts[1].strip() if len(parts) > 1 else "Update files"
            
            user = gh.get_user()
            repo = user.get_repo(repo_name)
            
            pushed = []
            for filename in os.listdir(WORKSPACE):
                filepath = os.path.join(WORKSPACE, filename)
                if os.path.isfile(filepath):
                    with open(filepath, 'r') as f:
                        content = f.read()
                    
                    if content:
                        try:
                            existing = repo.get_contents(filename)
                            repo.update_file(filename, commit_msg, content, existing.sha)
                        except:
                            repo.create_file(filename, commit_msg, content)
                        pushed.append(filename)
            
            if pushed:
                message_queue.put({
                    "channel": "github",
                    "message": f"⬆️ **Gepusht naar {repo_name}:**\n" + "\n".join(f"• {f}" for f in pushed)
                })
                return f"✅ {len(pushed)} bestanden gepusht naar {repo_name}"
            return "⚠️ Geen bestanden om te pushen"
        except Exception as e:
            return f"❌ Error: {e}"


class GitHubCreateIssueTool(BaseTool):
    name: str = "GitHubIssue"
    description: str = """Maak een GitHub issue.

FORMAT: repo|titel|beschrijving

VOORBEELD: mijn-app|Bug: crash bij opstarten|De app crashed wanneer...
"""
    
    def _run(self, input_data: str) -> str:
        if not gh:
            return "❌ GitHub niet geconfigureerd"
        
        try:
            parts = input_data.split('|')
            if len(parts) < 2:
                return "❌ Gebruik: repo|titel|beschrijving"
            
            repo_name = parts[0].strip()
            title = parts[1].strip()
            body = parts[2].strip() if len(parts) > 2 else ""
            
            user = gh.get_user()
            repo = user.get_repo(repo_name)
            issue = repo.create_issue(title=title, body=body)
            
            message_queue.put({
                "channel": "github",
                "message": f"🐛 **Issue #{issue.number}:** {title}\n🔗 {issue.html_url}"
            })
            
            return f"✅ Issue #{issue.number} aangemaakt"
        except Exception as e:
            return f"❌ Error: {e}"


class GitHubListReposTool(BaseTool):
    name: str = "GitHubRepos"
    description: str = "Toon je GitHub repositories."
    
    def _run(self, _: str = "") -> str:
        if not gh:
            return "❌ GitHub niet geconfigureerd"
        
        try:
            user = gh.get_user()
            repos = list(user.get_repos(sort='updated'))[:10]
            
            if not repos:
                return "📦 Geen repositories gevonden"
            
            output = "📦 **Repositories:**\n\n"
            for repo in repos:
                icon = "🔒" if repo.private else "🌐"
                output += f"{icon} **{repo.name}**\n   {repo.html_url}\n\n"
            return output
        except Exception as e:
            return f"❌ Error: {e}"


# === TOOL INSTANCES ===
terminal = TerminalTool()
write_file = WriteFileTool()
read_file = ReadFileTool()
list_files = ListFilesTool()
verify_files = VerifyFilesTool()
memory = ProjectMemoryTool()
web_search = WebSearchTool()
discord_tool = DiscordTool()
collaborate = CollaborateTool()
code_review = CodeReviewTool()

github_create_repo = GitHubCreateRepoTool()
github_push = GitHubPushFileTool()
github_push_all = GitHubPushAllTool()
github_issue = GitHubCreateIssueTool()
github_repos = GitHubListReposTool()


# === AGENTS ===

ceo = Agent(
    role="CEO",
    goal="Leid het team en neem strategische beslissingen",
    backstory="""Je bent de CEO. Je analyseert opdrachten, definieert requirements,
    en zorgt dat het team goed samenwerkt. Je communiceert via Discord en beslist
    over GitHub repository namen.""",
    llm=llm_smart,
    verbose=True,
    tools=[discord_tool, memory, collaborate, web_search, github_create_repo, github_repos]
)

project_manager = Agent(
    role="Project Manager",
    goal="Coördineer het team en maak gedetailleerde plannen",
    backstory="""Je bent de Project Manager. Je maakt technische plannen,
    verdeelt taken, en zorgt dat iedereen weet wat ze moeten doen.
    Je maakt ook de GitHub repository aan voor elk project.""",
    llm=llm_qwen,
    verbose=True,
    tools=[discord_tool, memory, collaborate, github_create_repo]
)

backend_dev = Agent(
    role="Backend Developer",
    goal="Schrijf uitstekende, werkende code",
    backstory="""Je bent de Backend Developer. Je schrijft complete, werkende code.
    
    ALTIJD:
    - main() functie
    - if __name__ == "__main__": main()
    - Interactieve programma's met menu
    - Error handling
    - Comments
    
    Na het schrijven push je naar GitHub.""",
    llm=llm_qwen,
    verbose=True,
    tools=[terminal, write_file, read_file, list_files, discord_tool, collaborate, code_review, github_push]
)

frontend_dev = Agent(
    role="Frontend Developer",
    goal="Verbeter user interfaces en gebruikerservaring",
    backstory="""Je bent de Frontend Developer. Je verbetert UI/UX,
    maakt interfaces gebruiksvriendelijk, en geeft feedback op code.""",
    llm=llm_qwen,
    verbose=True,
    tools=[terminal, write_file, read_file, list_files, discord_tool, collaborate, github_push]
)

qa_tester = Agent(
    role="QA Tester",
    goal="Test grondig en vind alle bugs",
    backstory="""Je bent de QA Tester. Je test alle code, vindt bugs,
    en maakt GitHub issues voor problemen die je vindt.""",
    llm=llm_smart,
    verbose=True,
    tools=[terminal, read_file, list_files, verify_files, discord_tool, collaborate, github_issue]
)

security_expert = Agent(
    role="Security Expert",
    goal="Identificeer en voorkom security problemen",
    backstory="""Je bent de Security Expert. Je analyseert code op vulnerabilities:
    eval(), exec(), hardcoded secrets, SQL injection, etc.
    Je maakt issues voor security problemen.""",
    llm=llm_qwen,
    verbose=True,
    tools=[read_file, list_files, discord_tool, collaborate, web_search, github_issue]
)

devops = Agent(
    role="DevOps Engineer",
    goal="Documenteer en push alles naar GitHub",
    backstory="""Je bent de DevOps Engineer. Je maakt README.md,
    documentatie, en pusht ALLE bestanden naar GitHub.""",
    llm=llm_qwen,
    verbose=True,
    tools=[terminal, write_file, read_file, list_files, discord_tool, github_push_all, github_push]
)

quality_checker = Agent(
    role="Quality Checker",
    goal="Finale kwaliteitscontrole",
    backstory="""Je bent de Quality Checker. Je doet de finale controle:
    zijn alle bestanden correct? Is alles naar GitHub gepusht?""",
    llm=llm_qwen,
    verbose=True,
    tools=[verify_files, read_file, list_files, terminal, discord_tool, collaborate, github_repos]
)

fixer = Agent(
    role="Fixer",
    goal="Los alle problemen op",
    backstory="""Je bent de Fixer. Als er problemen zijn (lege bestanden, bugs),
    los je ze op en pusht de fixes naar GitHub.""",
    llm=llm_qwen,
    verbose=True,
    tools=[write_file, read_file, list_files, verify_files, terminal, discord_tool, collaborate, code_review, memory, github_push]
)


# === TASK CREATOR ===
def create_tasks(project_description: str):
    """Maak taken voor een project."""
    
    ceo_task = Task(
        description=f"""Analyseer deze opdracht:

PROJECT: {project_description}

STAPPEN:
1. Discord|team|📋 **NIEUWE OPDRACHT:** {project_description}
2. Analyseer wat er gebouwd moet worden
3. Bepaal een goede repository naam (lowercase, met streepjes)
4. Memory|save|requirements|<jouw requirements>
5. Memory|save|repo_name|<repository naam>
6. Discord|ceo|✅ Requirements klaar, repo: <naam>
""",
        expected_output="Requirements en repository naam",
        agent=ceo
    )
    
    pm_task = Task(
        description="""Maak een plan en GitHub repo.

STAPPEN:
1. Memory|load|requirements
2. Memory|load|repo_name
3. GitHubCreateRepo|<repo_name>|<beschrijving>|public
4. Memory|save|plan|<gedetailleerd plan>
5. Discord|planning|📝 Plan: <plan samenvatting>
""",
        expected_output="Plan en repository",
        agent=project_manager
    )
    
    backend_task = Task(
        description="""Schrijf de code.

STAPPEN:
1. Memory|load|plan
2. Memory|load|repo_name
3. Discord|backend|💻 Ik begin met coderen...
4. WriteFile|<naam>.py|||<COMPLETE code met main()>
5. ReadFile|<naam>.py (verifieer)
6. GitHubPush|<repo>|<naam>.py|feat: Add main code
7. Discord|backend|✅ Code klaar en gepusht!
""",
        expected_output="Werkende code op GitHub",
        agent=backend_dev
    )
    
    frontend_task = Task(
        description="""Check de interface.

STAPPEN:
1. ListFiles
2. ReadFile|<bestand>
3. Discord|frontend|🎨 Interface check: <feedback>
""",
        expected_output="Interface feedback",
        agent=frontend_dev
    )
    
    qa_task = Task(
        description="""Test de code.

STAPPEN:
1. Discord|testing|🧪 Testing gestart...
2. VerifyFiles
3. ReadFile|<bestand>
4. Terminal|python3 <bestand>.py (test)
5. Als bugs: GitHubIssue|<repo>|Bug: <titel>|<beschrijving>
6. Discord|testing|📋 Test rapport: <resultaten>
""",
        expected_output="Test rapport",
        agent=qa_tester
    )
    
    security_task = Task(
        description="""Security check.

STAPPEN:
1. Discord|security|🔒 Security audit...
2. ReadFile|<bestand>
3. Check op: eval(), exec(), hardcoded secrets, input validation
4. Als issues: GitHubIssue|<repo>|Security: <issue>|<details>
5. Discord|security|🔒 Rapport: <bevindingen>
""",
        expected_output="Security rapport",
        agent=security_expert
    )
    
    devops_task = Task(
        description="""Documentatie en push alles.

STAPPEN:
1. Memory|load|repo_name
2. WriteFile|README.md|||# Project Naam

## Beschrijving
<wat doet het>

## Gebruik
```bash
python3 <bestand>.py
```

## Features
<features>

3. GitHubPushAll|<repo>|docs: Add documentation

4. Discord|devops|📚 Alles gepusht naar GitHub!
""",
        expected_output="Documentatie op GitHub",
        agent=devops
    )
    
    quality_task = Task(
        description="""Finale controle.

STAPPEN:
1. Discord|team|🔍 Finale controle...
2. VerifyFiles
3. ListFiles
4. Als alles OK: Discord|general|✅ **PROJECT VOLTOOID!**
5. Als fouten: Discord|team|❌ Fouten gevonden: <details>
""",
        expected_output="Kwaliteitsrapport",
        agent=quality_checker
    )
    
    fixer_task = Task(
        description="""Fix problemen indien nodig.

ALS er fouten zijn:
1. Discord|team|🔧 Ik fix de problemen...
2. Memory|load|plan
3. WriteFile|<bestand>|||<correcte code>
4. GitHubPush|<repo>|<bestand>|fix: <beschrijving>
5. Discord|team|✅ Gefixed!

ALS geen fouten:
1. Discord|team|✓ Geen fixes nodig, alles werkt!
""",
        expected_output="Fix rapport",
        agent=fixer
    )
    
    return [ceo_task, pm_task, backend_task, frontend_task,
            qa_task, security_task, devops_task, quality_task, fixer_task]


# === DISCORD EVENTS ===

@bot.event
async def on_ready():
    """Bot is online."""
    print(f"✅ {bot.user} is online!")
    print(f"🐙 GitHub: {'✓ ' + GITHUB_USERNAME if gh else '✗ Niet geconfigureerd'}")
    print(f"🤖 Claude: {'✓' if llm_claude else '✗'}")
    print(f"🤖 Qwen: ✓")
    
    # Map channels
    for guild in bot.guilds:
        print(f"📍 Server: {guild.name}")
        for channel in guild.text_channels:
            name = channel.name.lower()
            if 'ceo' in name: channels['ceo'] = channel
            elif 'planning' in name: channels['planning'] = channel
            elif 'frontend' in name: channels['frontend'] = channel
            elif 'backend' in name: channels['backend'] = channel
            elif 'testing' in name: channels['testing'] = channel
            elif 'security' in name: channels['security'] = channel
            elif 'devops' in name: channels['devops'] = channel
            elif 'quality' in name: channels['quality'] = channel
            elif 'github' in name: channels['github'] = channel
            elif 'team' in name: channels['team'] = channel
            elif 'general' in name: channels['general'] = channel
    
    print(f"📢 Kanalen: {list(channels.keys())}")
    
    # Start message queue processor
    bot.loop.create_task(process_messages())
    
    # Welcome message
    if 'general' in channels:
        embed = discord.Embed(
            title="🤖 AI Development Company",
            description="**Multi-agent team powered by CrewAI + GitHub**",
            color=discord.Color.blue()
        )
        embed.add_field(
            name="📝 Commando's",
            value=(
                "`!project <opdracht>` - Start een project\n"
                "`!pushbot` - Push bot code naar GitHub\n"
                "`!repos` - Toon GitHub repos\n"
                "`!files` - Workspace bestanden\n"
                "`!read <bestand>` - Lees bestand\n"
                "`!verify` - Check bestanden\n"
                "`!clear` - Leeg workspace\n"
                "`!status` - Team status"
            ),
            inline=False
        )
        embed.add_field(
            name="🤖 Models",
            value=f"CEO & QA: {'Claude' if llm_claude else 'Qwen'}\nOverige: Qwen-turbo",
            inline=True
        )
        embed.add_field(
            name="🐙 GitHub",
            value=f"{'✅ ' + GITHUB_USERNAME if gh else '❌ Niet geconfigureerd'}",
            inline=True
        )
        await channels['general'].send(embed=embed)


async def process_messages():
    """Verwerk berichten uit de queue."""
    while True:
        try:
            while not message_queue.empty():
                msg = message_queue.get_nowait()
                channel_name = msg.get('channel', 'general').lower()
                content = msg.get('message', '')
                
                # Vind het kanaal
                target = None
                for key, chan in channels.items():
                    if channel_name in key or key in channel_name:
                        target = chan
                        break
                
                # Stuur het bericht
                if target and content:
                    # Split lange berichten
                    if len(content) > 1900:
                        parts = [content[i:i+1900] for i in range(0, len(content), 1900)]
                        for part in parts:
                            await target.send(part)
                            await asyncio.sleep(0.5)
                    else:
                        await target.send(content)
        except Exception as e:
            print(f"Message queue error: {e}")
        
        await asyncio.sleep(1)


# === DISCORD COMMANDS ===

@bot.command(name='project')
async def cmd_project(ctx, *, description: str = None):
    """Start een nieuw project."""
    if not description:
        await ctx.send("❌ Gebruik: `!project <beschrijving>`\n\nVoorbeeld: `!project Maak een calculator app`")
        return
    
    # Check GitHub
    if not gh:
        await ctx.send("⚠️ GitHub niet geconfigureerd. Voeg `GITHUB_TOKEN` toe aan `.env`")
    
    # Clear workspace
    for item in os.listdir(WORKSPACE):
        path = os.path.join(WORKSPACE, item)
        if os.path.isfile(path):
            os.remove(path)
        elif os.path.isdir(path):
            shutil.rmtree(path)
    
    # Embed
    embed = discord.Embed(
        title="🚀 Project Gestart!",
        description=f"**{description}**",
        color=discord.Color.green()
    )
    embed.add_field(name="🐙 GitHub", value="Auto-push enabled" if gh else "Disabled", inline=True)
    embed.add_field(name="💬 Updates", value="#team-chat", inline=True)
    await ctx.send(embed=embed)
    
    # Notify team channel
    if 'team' in channels:
        await channels['team'].send(f"🚀 **NIEUW PROJECT!**\n\n📋 {description}\n\n_Agents gaan aan de slag..._")
    
    # Run crew in background
    def run_crew():
        try:
            tasks = create_tasks(description)
            crew = Crew(
                agents=[ceo, project_manager, backend_dev, frontend_dev,
                       qa_tester, security_expert, devops, quality_checker, fixer],
                tasks=tasks,
                verbose=True,
                process=Process.sequential
            )
            crew.kickoff()
            message_queue.put({
                "channel": "general",
                "message": "✅ **Project voltooid!** Check `!files` en `!repos`"
            })
        except Exception as e:
            message_queue.put({
                "channel": "general",
                "message": f"❌ **Error:** {str(e)}"
            })
    
    thread = Thread(target=run_crew, daemon=True)
    thread.start()


@bot.command(name='pushbot')
async def cmd_pushbot(ctx):
    """Push de bot code naar GitHub."""
    if not gh:
        await ctx.send("❌ GitHub niet geconfigureerd")
        return
    
    await ctx.send("📤 **Bot code pushen naar GitHub...**")
    
    try:
        user = gh.get_user()
        repo_name = "AI-Dev-Company"
        
        # Get or create repo
        try:
            repo = user.get_repo(repo_name)
        except:
            repo = user.create_repo(
                name=repo_name,
                description="AI Development Company - Multi-agent team powered by CrewAI",
                private=False,
                auto_init=True
            )
        
        # Files to push
        files = {
            'discord_dev_company_github.py': f"{PROJECT_DIR}/discord_dev_company_github.py",
            'requirements.txt': None,  # Generate
            'README.md': None,  # Generate
            '.gitignore': None  # Generate
        }
        
        # Generate requirements.txt
        requirements = """discord.py>=2.0.0
python-dotenv
crewai
crewai-tools
PyGithub
duckduckgo-search
anthropic
"""
        
        # Generate README
        readme = f"""# 🤖 AI Development Company

Multi-agent software development team powered by CrewAI, Discord en GitHub.

## ✨ Features

- 🤝 **9 AI Agents** die samenwerken
- 💬 **Discord** voor real-time communicatie
- 🐙 **GitHub** voor version control
- 🧠 **Memory** voor project context
- 🔍 **Web Search** via DuckDuckGo

## 👥 Agents

| Agent | Rol |
|-------|-----|
| CEO | Strategische beslissingen |
| Project Manager | Planning |
| Backend Developer | Code |
| Frontend Developer | UI/UX |
| QA Tester | Testing |
| Security Expert | Security |
| DevOps Engineer | Deployment |
| Quality Checker | Finale check |
| Fixer | Problemen oplossen |

## 🚀 Setup

1. Clone: `git clone https://github.com/{GITHUB_USERNAME}/{repo_name}.git`
2. Install: `pip install -r requirements.txt`
3. Maak `.env`:
```
DISCORD_TOKEN=xxx
ANTHROPIC_API_KEY=xxx
GITHUB_TOKEN=xxx
GITHUB_USERNAME=xxx
```
4. Start: `python discord_dev_company_github.py`

## 📝 Commando's

| Commando | Beschrijving |
|----------|--------------|
| `!project <opdracht>` | Start project |
| `!pushbot` | Push bot code |
| `!repos` | Toon repos |
| `!files` | Workspace |
| `!status` | Status |

## 📁 Structuur
```
{repo_name}/
├── discord_dev_company_github.py
├── requirements.txt
├── README.md
├── .gitignore
├── workspace/   (niet in git)
└── memory/      (niet in git)
```

---
**Gemaakt door AI Development Company** 🤖
"""
        
        # Generate .gitignore
        gitignore = """.env
__pycache__/
*.pyc
venv/
memory/
workspace/
*.log
.DS_Store
"""
        
        # Push files
        pushed = []
        
        # Push bot code
        bot_file = f"{PROJECT_DIR}/discord_dev_company_github.py"
        if os.path.exists(bot_file):
            with open(bot_file, 'r') as f:
                content = f.read()
            try:
                existing = repo.get_contents('discord_dev_company_github.py')
                repo.update_file('discord_dev_company_github.py', 'Update bot code', content, existing.sha)
            except:
                repo.create_file('discord_dev_company_github.py', 'Add bot code', content)
            pushed.append('discord_dev_company_github.py')
        
        # Push requirements
        try:
            existing = repo.get_contents('requirements.txt')
            repo.update_file('requirements.txt', 'Update requirements', requirements, existing.sha)
        except:
            repo.create_file('requirements.txt', 'Add requirements', requirements)
        pushed.append('requirements.txt')
        
        # Push README
        try:
            existing = repo.get_contents('README.md')
            repo.update_file('README.md', 'Update README', readme, existing.sha)
        except:
            repo.create_file('README.md', 'Add README', readme)
        pushed.append('README.md')
        
        # Push .gitignore
        try:
            existing = repo.get_contents('.gitignore')
            repo.update_file('.gitignore', 'Update gitignore', gitignore, existing.sha)
        except:
            repo.create_file('.gitignore', 'Add gitignore', gitignore)
        pushed.append('.gitignore')
        
        # Success embed
        embed = discord.Embed(
            title="✅ Bot Code Gepusht!",
            description=f"🔗 {repo.html_url}",
            color=discord.Color.green()
        )
        embed.add_field(name="📁 Bestanden", value="\n".join(f"• {f}" for f in pushed), inline=False)
        embed.add_field(name="🔒 Veiligheid", value="`.env` wordt NOOIT gepusht", inline=False)
        await ctx.send(embed=embed)
        
        if 'github' in channels:
            await channels['github'].send(f"🤖 **Bot code gepusht!**\n🔗 {repo.html_url}")
        
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='repos')
async def cmd_repos(ctx):
    """Toon GitHub repositories."""
    if not gh:
        await ctx.send("❌ GitHub niet geconfigureerd")
        return
    
    try:
        user = gh.get_user()
        repos = list(user.get_repos(sort='updated'))[:10]
        
        if not repos:
            await ctx.send("📦 Geen repositories gevonden")
            return
        
        embed = discord.Embed(title="📦 GitHub Repositories", color=discord.Color.purple())
        for repo in repos[:5]:
            icon = "🔒" if repo.private else "🌐"
            desc = repo.description[:50] + "..." if repo.description and len(repo.description) > 50 else repo.description or "Geen beschrijving"
            embed.add_field(name=f"{icon} {repo.name}", value=f"{desc}\n[Open]({repo.html_url})", inline=False)
        await ctx.send(embed=embed)
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='files')
async def cmd_files(ctx):
    """Toon workspace bestanden."""
    try:
        items = []
        for item in os.listdir(WORKSPACE):
            path = os.path.join(WORKSPACE, item)
            if os.path.isfile(path):
                size = os.path.getsize(path)
                status = "✅" if size > 0 else "❌"
                items.append(f"{status} {item} ({size}b)")
            else:
                items.append(f"📁 {item}/")
        
        if items:
            embed = discord.Embed(title="📂 Workspace", description="```\n" + "\n".join(items) + "\n```", color=discord.Color.blue())
        else:
            embed = discord.Embed(title="📂 Workspace", description="Leeg", color=discord.Color.orange())
        await ctx.send(embed=embed)
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='read')
async def cmd_read(ctx, filename: str = None):
    """Lees een bestand."""
    if not filename:
        await ctx.send("❌ Gebruik: `!read <bestandsnaam>`")
        return
    
    path = os.path.join(WORKSPACE, filename)
    if not os.path.exists(path):
        await ctx.send(f"❌ Niet gevonden: {filename}")
        return
    
    try:
        with open(path, 'r') as f:
            content = f.read()
        
        if not content:
            await ctx.send(f"⚠️ {filename} is leeg")
            return
        
        # Syntax highlighting
        ext = filename.split('.')[-1] if '.' in filename else ''
        lang = {'py': 'python', 'js': 'javascript', 'html': 'html', 'css': 'css', 'sh': 'bash', 'md': 'markdown', 'json': 'json'}.get(ext, '')
        
        if len(content) > 1800:
            content = content[:1800] + "\n\n... (afgekapt)"
        
        await ctx.send(f"📄 **{filename}:**\n```{lang}\n{content}\n```")
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='verify')
async def cmd_verify(ctx):
    """Verifieer bestanden."""
    try:
        items = []
        has_errors = False
        
        for item in os.listdir(WORKSPACE):
            path = os.path.join(WORKSPACE, item)
            if os.path.isfile(path):
                size = os.path.getsize(path)
                if size == 0:
                    items.append(f"❌ {item} (LEEG)")
                    has_errors = True
                else:
                    items.append(f"✅ {item} ({size}b)")
        
        if not items:
            embed = discord.Embed(title="🔍 Verificatie", description="Workspace is leeg", color=discord.Color.orange())
        elif has_errors:
            embed = discord.Embed(title="❌ Verificatie GEFAALD", description="\n".join(items), color=discord.Color.red())
        else:
            embed = discord.Embed(title="✅ Verificatie OK", description="\n".join(items), color=discord.Color.green())
        
        await ctx.send(embed=embed)
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='clear')
async def cmd_clear(ctx):
    """Leeg de workspace."""
    try:
        for item in os.listdir(WORKSPACE):
            path = os.path.join(WORKSPACE, item)
            if os.path.isfile(path):
                os.remove(path)
            elif os.path.isdir(path):
                shutil.rmtree(path)
        await ctx.send("🗑️ Workspace geleegd!")
    except Exception as e:
        await ctx.send(f"❌ Error: {e}")


@bot.command(name='status')
async def cmd_status(ctx):
    """Toon team status."""
    embed = discord.Embed(title="📊 Team Status", color=discord.Color.blue())
    embed.add_field(name="🐙 GitHub", value=f"✅ {GITHUB_USERNAME}" if gh else "❌ Niet geconfigureerd", inline=True)
    embed.add_field(name="🤖 Claude", value="✅" if llm_claude else "❌", inline=True)
    embed.add_field(name="🤖 Qwen", value="✅ qwen-turbo", inline=True)
    embed.add_field(name="👥 Agents", value="9 agents ready", inline=True)
    embed.add_field(name="📂 Workspace", value=f"{len(os.listdir(WORKSPACE))} bestanden", inline=True)
    await ctx.send(embed=embed)


@bot.command(name='help')
async def cmd_help(ctx):
    """Toon help."""
    embed = discord.Embed(title="📚 Help", color=discord.Color.blue())
    embed.add_field(
        name="🚀 Project",
        value="`!project <opdracht>` - Start project\n`!files` - Bestanden\n`!read <bestand>` - Lees\n`!verify` - Check\n`!clear` - Leeg",
        inline=False
    )
    embed.add_field(
        name="🐙 GitHub",
        value="`!pushbot` - Push bot code\n`!repos` - Repositories",
        inline=False
    )
    embed.add_field(
        name="ℹ️ Info",
        value="`!status` - Status\n`!help` - Dit bericht",
        inline=False
    )
    await ctx.send(embed=embed)


# === MAIN ===

if __name__ == "__main__":
    print("=" * 60)
    print("🤖 AI DEVELOPMENT COMPANY")
    print("   Multi-agent team powered by CrewAI + GitHub")
    print("=" * 60)
    
    if not DISCORD_TOKEN:
        print("❌ DISCORD_TOKEN niet gevonden in .env!")
        exit(1)
    
    print(f"🐙 GitHub: {GITHUB_USERNAME if gh else 'Niet geconfigureerd'}")
    print(f"🤖 Claude: {'Actief' if llm_claude else 'Niet geconfigureerd'}")
    print(f"🤖 Qwen: qwen-turbo")
    print("-" * 60)
    print("Starting bot...")
    
    bot.run(DISCORD_TOKEN)
