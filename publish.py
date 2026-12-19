"""One-time installation to a new public GitHub repository. Requires Python, git and gh."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import subprocess
import time
import sys

ROOT = Path(__file__).resolve().parent
REPO = "bay-ai-events"
WORKFLOW = ".github/workflows/pages.yml"
# Publish only the project's files, even when launched in a working directory
# that also contains local credentials, browser captures or private notes.
SOURCE_MODULES = ("campus", "forum", "stat", "directory", "hk", "industry", "luma", "sz")
FILES = [
    "index.html", "style.css", "app.js", "bayline.svg", "dmsans.woff2", "OFL.txt",
    "harbour.webp", "events-a.webp", "events-b.webp",
    "events.json", "curated.json", "web_events.json",
    "refresh.py", "academic.py", "languages.py", "photos.py", "event_duplicates.py", "event_topics.py",
    "test_events.py", "test_announcement_languages.py", "test_event_duplicates.py",
    *[f"{name}_sources.py" for name in SOURCE_MODULES],
    *[f"test_{name}_sources.py" for name in SOURCE_MODULES],
    "requirements.txt", "publish.py", "README.md",
]


def run(*args, cwd=ROOT, output=False):
    result = subprocess.run(args, check=True, cwd=cwd, text=True, stdout=subprocess.PIPE if output else None)
    return result.stdout.strip() if output else ""


def publish():
    if not all(shutil.which(i) for i in ("gh","git")):
        sys.exit("Install Git and GitHub CLI (gh), then run this script again.")
    for name in FILES + [WORKFLOW]:
        if not (ROOT / name).is_file():
            sys.exit("Extract the entire archive before publishing. Missing " + name)
    if subprocess.call(["gh","auth","status","--hostname","github.com"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
        run("gh","auth","login","--hostname","github.com","--git-protocol","https","--web","--scopes","workflow")
    account = json.loads(run("gh","api","--hostname","github.com","user",output=True))
    owner = account["login"]
    repo = f"{owner}/{REPO}"
    print(f"Publishing to a new PUBLIC repository on GitHub as {repo}. Existing repositories will not be overwritten.", flush=True)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        def git(*args):
            run("git",*args,cwd=root)
        def commit(msg):
            git("-c", "user.name="+owner, "-c", f"user.email={account['id']}+{owner}@users.noreply.github.com", "commit", "-m", msg)
            git("-c","credential.helper=","-c","credential.helper=!gh auth git-credential","push","origin","HEAD:main")
        for name in FILES:
            shutil.copyfile(ROOT/name,root/name)
        git("init","-b","main")
        git("add","--",*FILES)
        run("gh","repo","create",repo,"--public","--description","Daily AI events in Shenzhen and Hong Kong",cwd=root)
        git("remote","add","origin",f"https://github.com/{repo}.git")
        commit("Create Bayline AI event calendar")
        settings=json.loads(run("gh","api","--hostname","github.com","--method","POST",f"repos/{repo}/pages","-f","build_type=workflow",output=True))
        (root/WORKFLOW).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/WORKFLOW,root/WORKFLOW)
        git("add",WORKFLOW)
        commit("Refresh listings every morning and publish to GitHub Pages")
    print(f"Watching https://github.com/{repo}/actions",flush=True)
    for _ in range(18):
        recent=json.loads(run("gh","run","list","-R",repo,"--limit","1","--json","databaseId",output=True))
        if recent:
            run("gh","run","watch",str(recent[0]["databaseId"]),"-R",repo,"--exit-status")
            print("Published:", settings["html_url"])
            return
        time.sleep(5)
    print("The files are uploaded. Verify the first run on the Actions tab.")


if __name__ == "__main__":
    try:
        publish()
    except subprocess.CalledProcessError as error:
        sys.exit(f"Publication stopped. Read the GitHub message above and the recovery steps in README.md. Exit status {error.returncode}.")
