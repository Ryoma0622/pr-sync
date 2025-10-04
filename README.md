# GitHub PR Sync Lambda Function

A serverless system that synchronizes Pull Requests between two GitHub repositories on different GitHub servers.

## Project Structure

```
├── src/
│   ├── models/          # Data models
│   ├── services/        # Business logic services
│   ├── clients/         # GitHub API clients
│   └── __init__.py
├── lambda_function.py   # AWS Lambda entry point
├── requirements.txt     # Python dependencies
└── README.md           # This file
```

## Features

- Automatically copies new PRs from source to target repository
- Synchronizes merge status between repositories
- Runs every 5 minutes via CloudWatch Events
- Stateless operation using GitHub CLI authentication

## Configuration

The function requires the following environment variables:
- `SOURCE_REPO_URL`: Source repository URL
- `TARGET_REPO_URL`: Target repository URL
- `SOURCE_GITHUB_TOKEN`: Authentication token for source server
- `TARGET_GITHUB_TOKEN`: Authentication token for target server

## Deployment

This function is designed to be deployed as an AWS Lambda function with CloudWatch Events trigger.