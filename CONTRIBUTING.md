# Contributing

Thank you for your interest in contributing to the **Disease Outbreak Prediction System**!

## Getting Started

1. Fork the repository and clone it locally.
2. Create a feature branch from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   ```
3. Follow the setup instructions in [README.md](README.md) to run the frontend and backend locally.

## Guidelines

- **Never commit secrets**: Do not commit `.env`, `.env.local`, API keys, MongoDB credentials, or personal data. Update `.env.example` or `backend/.env.example` when adding new environment variables.
- **Keep paths intact**: The ML pipeline relies on `utils/paths.py` relative to the repository root; avoid moving `api/`, `data/`, `datasets/`, `models/`, `preprocessing/`, `training/`, or `utils/` without updating imports and path helpers.
- **Test before submitting**:
  - Frontend: run `npm run build` to verify there are no compilation or bundling errors.
  - Backend: run `python -m unittest discover -s tests -v` from inside `backend/`.
- **Keep PRs focused**: Write clear commit messages and explain what changed and why.
