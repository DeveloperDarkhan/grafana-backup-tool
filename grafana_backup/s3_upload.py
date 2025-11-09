import os
import boto3
from botocore.exceptions import NoCredentialsError, ClientError
from boto3.s3.transfer import TransferConfig

from grafana_backup.s3_common import get_s3_object


def main(args, settings):
    backup_dir = settings.get('BACKUP_DIR')
    timestamp = settings.get('TIMESTAMP')

    s3_file_name = '{0}.tar.gz'.format(timestamp)
    archive_file = '{0}/{1}'.format(backup_dir, s3_file_name)

    s3_object = get_s3_object(settings, s3_file_name=s3_file_name)

    # Configure multipart to avoid ingress "Request Entity Too Large" by splitting the upload into parts.
    # Defaults: 16 MB parts, always use multipart for files >= 5 MB.
    # You can override via env S3_MULTIPART_CHUNK_SIZE_MB and S3_MULTIPART_THRESHOLD_MB.
    chunk_mb = int(os.getenv('S3_MULTIPART_CHUNK_SIZE_MB', '16'))
    threshold_mb = int(os.getenv('S3_MULTIPART_THRESHOLD_MB', '5'))
    # S3 multipart minimum part size is 5 MB (except the last part); enforce it.
    chunk_mb = max(chunk_mb, 5)
    threshold_mb = max(threshold_mb, 5)
    transfer_config = TransferConfig(
        multipart_threshold=threshold_mb * 1024 * 1024,
        multipart_chunksize=chunk_mb * 1024 * 1024,
        max_concurrency=int(os.getenv('S3_MULTIPART_MAX_CONCURRENCY', '2')),
        use_threads=True,
    )

    try:
        # Use high-level managed transfer with multipart
        s3_object.upload_file(archive_file, Config=transfer_config)
        print("Upload to S3 was successful (multipart: chunk={}MB, threshold={}MB)".format(chunk_mb, threshold_mb))
    except FileNotFoundError:  # noqa: F821
        print("The file was not found")
        return False
    except NoCredentialsError:
        print("Credentials not available")
        return False
    except ClientError as e:
        # Commonly: 413 (Request Entity Too Large) if ingress limits; multipart should mitigate this
        print("S3 upload failed: {}".format(e))
        return False

    return True
