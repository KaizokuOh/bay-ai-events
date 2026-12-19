# Bayline

AI events in Shenzhen and Hong Kong, in English and Chinese. All times use UTC+8. The calendar, search, filters, local bookmarks and individual iCalendar downloads work entirely in the browser.

## Publish on GitHub Pages

Use a public repository for free GitHub Pages hosting. The supplied workflow uses a standard GitHub-hosted Linux runner and the built-in GitHub token. It needs no paid service or event API key.

### Automatic setup on your computer

1. Install [Git](https://git-scm.com/downloads), [GitHub CLI](https://cli.github.com/) and [Python 3.12](https://www.python.org/downloads/).
2. Unzip the project including the hidden .github folder. Open a terminal in the extracted project folder.
3. On Windows run `py publish.py`. On macOS or Linux run `python3 publish.py`. Follow GitHub's sign-in prompt. If already signed in, verify the account first using `gh auth status`.

The setup script creates a new public repository named **bay-ai-events** in your personal account. It uploads the project, enables Pages, adds the workflow, and watches the first deployment. It stops if the repository name is taken. The final site address will be https://YOUR-USERNAME.github.io/bay-ai-events/ unless your account uses a custom domain.

### Manual setup or recovery

1. Create an empty [public repository](https://github.com/new) named **bay-ai-events**. Use main as the default branch. If the script already created this repository, open that one.
2. Upload the top-level site files, JSON data, Python files and requirements.txt. Commit to main. Skip files already uploaded.
3. Under **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**.
4. If missing, create **.github/workflows/pages.yml** using **Add file → Create new file**. Copy the exact contents of the matching file from the ZIP. Commit to main. Uploading only the ZIP will not deploy a website.
5. Open **Actions → Refresh and publish Bayline**. If needed, use **Run workflow** on main. Open the URL shown under the successful publish job.
6. If the GitHub CLI previously lacked the workflow permission, use the web editor for step 4. If the site deploys but the cache commit is rejected, check branch rules and Actions permissions in the repository.

## Daily operation

The workflow runs on a push to main, manually, and at 00:47 UTC (08:47 Shenzhen and Hong Kong time) daily. GitHub may delay scheduled jobs. It validates the scripts, downloads public listings, filters for local AI events, combines known duplicates, saves the latest JSON in the repository, and deploys just the public files. All source links open separately. Open the update time in the header to see each feed’s last successful check.

If one source fails, unexpired entries from that feed are retained for up to seven days. If all feeds fail the current site stays published. The browser hides expired entries and checks for fresh data every 15 minutes and on returning to the tab. Scheduled jobs in public repositories can be disabled after 60 days without repository activity. If updates stop, check the Actions tab, re-enable the workflow if needed, and run it manually.

## Data and scope

- [Yat’s List (yatslist.com)](https://yatslist.com/) supplies city listings, translations and organizer links. Each of its event detail views credits the corresponding listing. Use Registration for the organizer's registration page when available.
- [Shenzhen Assistant](https://shenzhenassistant.com/events), [GMAsia](https://gmasia.ai/feeds/), [HKSTP](https://aiforall.hkstp.org/) and [HKUST CSE](https://cse.hkust.edu.hk/pg/seminars/) add developer, conference, workshop and research events.
- Additional organizer announcements in curated.json expire automatically. These are manually selected and may need review if dates change. To add one, follow an existing example. Date-only multi-day events use an inclusive final day.
- Discovery is based on public listings and keywords. Coverage, classification and admission details can be incomplete. Verify with the organizer. Some listings are available in only one language.
- The date controls and calendar use the local start date. A conference spanning multiple days appears on its first date only. Today includes sessions that began today and are still in progress. The default Discover view shows upcoming starts.
- Each listing can carry several topics. Choose any combination of AI Research, Robotics, Applied AI and Chips & Data Centers to see events matching at least one selected topic. The refresh checks English and Chinese titles and descriptions, with reviewed overrides in refresh.py. The Chips & Data Centers tag requires a clear headline or programme focus such as chip design, GPU architecture or data center cooling. General embedded systems and mobile computing alone do not qualify.
- When a supported listing provides a cover, the browser requests it directly from the source's image host without a referrer. The cover may be an organizer's poster. If the cover is missing or cannot load, the site uses a local illustrative photograph and credits the photographer in the event details. The Hong Kong skyline banner is the original AI-generated illustration. The bundled photographs use the [Unsplash License](https://unsplash.com/license). The daily refresh does not generate images.
- Saved events are local to the current browser and device. Individual calendar downloads are snapshots. The web font DM Sans is bundled under the license in OFL.txt.

## Local maintenance

Use Python 3.12. Install dependencies and run checks in the project directory.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python refresh.py
python -m http.server 8000 --bind 127.0.0.1
```

Visit http://127.0.0.1:8000/. Opening index.html directly from disk can block JSON loading.

See [Pages setup](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) and [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
