# Requirements Document

## Introduction

This feature implements a serverless batch system that synchronizes Pull Requests between two GitHub repositories hosted on different GitHub servers. The system runs on AWS Lambda with a 5-minute interval to copy new PRs from a source repository to a target repository and synchronize merge status. The solution is designed to be stateless and idempotent, handling private repositories through GitHub CLI authentication.

## Requirements

### Requirement 1

**User Story:** As a development team, I want to automatically copy PRs from our source GitHub repository to a target repository on a different GitHub server, so that we can maintain synchronized development workflows across different GitHub instances.

#### Acceptance Criteria

1. WHEN a new PR is created in the source repository THEN the system SHALL create a corresponding PR in the target repository with the same title, description, and branch structure
2. WHEN the system runs THEN it SHALL only process PRs that don't already exist in the target repository to maintain idempotency
3. WHEN copying a PR THEN the system SHALL preserve the original PR's metadata including title, description, and source/target branch names
4. IF a PR already exists in the target repository THEN the system SHALL skip creating a duplicate PR

### Requirement 2

**User Story:** As a development team, I want merged PRs in the source repository to be automatically merged in the target repository, so that both repositories maintain the same merge state.

#### Acceptance Criteria

1. WHEN a source PR is merged THEN the system SHALL merge the corresponding PR in the target repository
2. WHEN checking merge status THEN the system SHALL identify target PRs that correspond to merged source PRs
3. WHEN merging a target PR THEN the system SHALL use the same merge method as the source PR if possible
4. IF a target PR cannot be merged THEN the system SHALL log the error and continue processing other PRs

### Requirement 3

**User Story:** As a system administrator, I want to configure the source and target repositories using URLs, so that the system can work with different GitHub organizations and repository names.

#### Acceptance Criteria

1. WHEN configuring the system THEN it SHALL accept source repository URL as a parameter
2. WHEN configuring the system THEN it SHALL accept target repository URL as a parameter
3. WHEN processing repositories THEN the system SHALL extract organization and repository names from the provided URLs
4. IF repository URLs are invalid THEN the system SHALL fail with a clear error message

### Requirement 4

**User Story:** As a system administrator, I want the system to authenticate with both GitHub servers using tokens, so that it can access private repositories.

#### Acceptance Criteria

1. WHEN accessing repositories THEN the system SHALL use GitHub CLI (gh command) for authentication
2. WHEN authenticating THEN the system SHALL support tokens for both source and target GitHub servers
3. WHEN authentication fails THEN the system SHALL log the error and terminate execution
4. IF repositories are private THEN the system SHALL successfully authenticate and access them

### Requirement 5

**User Story:** As a development team, I want the synchronization to run every 5 minutes automatically, so that PRs are kept up-to-date without manual intervention.

#### Acceptance Criteria

1. WHEN deployed to AWS Lambda THEN the system SHALL execute every 5 minutes using a scheduled trigger
2. WHEN executing THEN the system SHALL complete both PR copying and merge synchronization in a single run
3. WHEN an execution fails THEN the system SHALL not implement retry logic, relying on the next scheduled execution
4. WHEN executing THEN the system SHALL operate statelessly without requiring persistent storage

### Requirement 6

**User Story:** As a development team, I want the system to handle errors gracefully with minimal validation, so that it can run reliably in a serverless environment with basic error handling.

#### Acceptance Criteria

1. WHEN errors occur THEN the system SHALL log error messages for debugging
2. WHEN validation fails THEN the system SHALL provide basic error messages
3. WHEN GitHub API calls fail THEN the system SHALL continue processing other PRs when possible
4. IF critical configuration is missing THEN the system SHALL terminate with an appropriate error message

### Requirement 7

**User Story:** As a development team, I want the system to exclude PR comments and detailed metadata from synchronization, so that the synchronization process remains simple and efficient.

#### Acceptance Criteria

1. WHEN copying PRs THEN the system SHALL NOT synchronize PR comments
2. WHEN copying PRs THEN the system SHALL NOT synchronize review comments
3. WHEN copying PRs THEN the system SHALL NOT synchronize approval status
4. WHEN copying PRs THEN the system SHALL focus only on basic PR information (title, description, branches) and merge status