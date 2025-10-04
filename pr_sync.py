import json
import logging
from typing import Dict, Any

from src.services.configuration_manager import ConfigurationManager
from src.clients.github_client import GitHubClient, GitHubClientError
from src.services.pr_synchronizer import PRSynchronizer

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)
if not logger.hasHandlers():
    handler = logging.StreamHandler()
    formatter = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)

def pr_sync() -> Dict[str, Any]:
    """
    Main Lambda handler entry point for GitHub PR synchronization.

    Args:
        event: AWS Lambda event data
        context: AWS Lambda context object

    Returns:
        Dict containing execution results and status
    """
    logger.info("GitHub PR Sync Lambda function started")

    try:
        # Initialize configuration manager
        config_manager = ConfigurationManager()
        logger.info("Configuration manager initialized")

        # Load and validate configuration
        logger.info("Loading and validating configuration...")
        config_manager.validate_configuration()

        source_repo_url = config_manager.get_source_repo_url()
        target_repo_url = config_manager.get_target_repo_url()
        source_token = config_manager.get_source_token()
        target_token = config_manager.get_target_token()

        logger.info(f"Configuration loaded - Source: {source_repo_url}, Target: {target_repo_url}")

        # Extract GitHub server URLs
        source_server_url = config_manager.get_github_server_url(source_repo_url)
        target_server_url = config_manager.get_github_server_url(target_repo_url)

        # Initialize GitHub clients
        logger.info("Initializing GitHub clients...")
        source_client = GitHubClient(source_server_url, source_token)
        target_client = GitHubClient(target_server_url, target_token)

        # Authenticate with both GitHub servers
        logger.info("Authenticating with GitHub servers...")
        source_client.authenticate()
        target_client.authenticate()

        logger.info("GitHub clients initialized and authenticated successfully")

        # Initialize PR synchronizer
        pr_synchronizer = PRSynchronizer(source_client, target_client)
        logger.info("PR synchronizer initialized")

        # Execute PR synchronization orchestration
        logger.info("Starting PR synchronization orchestration...")

        # Step 1: Synchronize new PRs from source to target
        logger.info("Step 1: Synchronizing new PRs...")
        new_pr_result = pr_synchronizer.sync_new_prs(source_repo_url, target_repo_url)
        logger.info(f"New PR sync completed: {new_pr_result.success_count}/{new_pr_result.processed_count} successful")

        # Step 2: Synchronize merge status from source to target
        logger.info("Step 2: Synchronizing merge status...")
        merge_result = pr_synchronizer.sync_merged_prs(source_repo_url, target_repo_url)
        logger.info(f"Merge sync completed: {merge_result.success_count}/{merge_result.processed_count} successful")

        # Compile execution results and statistics
        total_processed = new_pr_result.processed_count + merge_result.processed_count
        total_successful = new_pr_result.success_count + merge_result.success_count
        total_errors = new_pr_result.error_count + merge_result.error_count
        all_errors = new_pr_result.errors + merge_result.errors

        # Log final results
        logger.info(f"PR synchronization orchestration completed")
        logger.info(f"Total processed: {total_processed}, Successful: {total_successful}, Errors: {total_errors}")

        if all_errors:
            logger.warning(f"Errors encountered during execution: {all_errors}")

        # Determine overall status
        if total_errors == 0:
            overall_status = 'success'
            status_code = 200
        elif total_successful > 0:
            overall_status = 'partial_success'
            status_code = 200
        else:
            overall_status = 'failed'
            status_code = 500

        # Return execution results and statistics
        return {
            'statusCode': status_code,
            'body': json.dumps({
                'message': 'PR synchronization completed',
                'status': overall_status,
                'statistics': {
                    'total_processed': total_processed,
                    'total_successful': total_successful,
                    'total_errors': total_errors,
                    'new_pr_sync': {
                        'processed': new_pr_result.processed_count,
                        'successful': new_pr_result.success_count,
                        'errors': new_pr_result.error_count
                    },
                    'merge_sync': {
                        'processed': merge_result.processed_count,
                        'successful': merge_result.success_count,
                        'errors': merge_result.error_count
                    }
                },
                'errors': all_errors if all_errors else []
            })
        }

    except ValueError as e:
        # Configuration validation errors
        error_msg = f"Configuration error: {str(e)}"
        logger.error(error_msg)
        return {
            'statusCode': 400,
            'body': json.dumps({
                'message': error_msg,
                'status': 'configuration_error'
            })
        }

    except GitHubClientError as e:
        # GitHub authentication or API errors
        error_msg = f"GitHub client error: {str(e)}"
        logger.error(error_msg)
        return {
            'statusCode': 401,
            'body': json.dumps({
                'message': error_msg,
                'status': 'github_error'
            })
        }

    except Exception as e:
        # Unexpected errors
        error_msg = f"Lambda execution failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({
                'message': error_msg,
                'status': 'error'
            })
        }

if __name__ == "__main__":
    logger.info("----- PR Sync Started -------")
    result = pr_sync()
    logger.info(f"PR Sync Result: {result}")
    logger.info("----- PR Sync Finished ------")
