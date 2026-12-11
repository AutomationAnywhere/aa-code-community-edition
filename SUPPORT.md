# Support

Automation Anywhere Code (`automation-anywhere`) is **community supported**. There is no service-level agreement, no guaranteed response time and no
warranty (see `LICENSE`). Help comes from other users and the maintainers on a best-effort basis.

* **Something broke or behaved oddly:** open an issue using the *Bug* template. Say what you asked for, what happened, and the
  plugin version (`python3 scripts/setup.py check` prints it). Remove tenant names, usernames, keys and customer data first.
* **You learned something that worked differently than the skills say:** run `/automation-anywhere:improve`, which scrubs and
  submits it as a *Learning* issue.
* **A question or idea:** open an issue and say it is a question.
* **A security problem:** do not open a public issue. Follow `SECURITY.md`.

Before asking, `python3 scripts/setup.py check` tells you whether your connection, dependencies and catalog are healthy, and the
Troubleshooting section of `README.md` covers the common causes. Your Control Room, its packages and its permissions are yours;
the plugin acts with the permissions of the API user you give it.
