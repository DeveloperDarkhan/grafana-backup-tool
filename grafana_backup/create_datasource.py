import json
from grafana_backup.dashboardApi import create_datasource, search_datasource


def main(args, settings, file_path):
    grafana_url = settings.get('GRAFANA_URL')
    http_get_headers = settings.get('HTTP_GET_HEADERS')
    http_post_headers = settings.get('HTTP_POST_HEADERS')
    verify_ssl = settings.get('VERIFY_SSL')
    client_cert = settings.get('CLIENT_CERT')
    debug = settings.get('DEBUG')

    with open(file_path, 'r') as f:
        data = f.read()

    datasource = json.loads(data)

    # If a datasource with the same UID already exists (e.g., provisioned by Helm), skip creating it.
    ds_uid = datasource.get('uid')
    if ds_uid:
        (status, existing) = search_datasource(grafana_url, http_get_headers, verify_ssl, client_cert, debug)
        if status == 200 and isinstance(existing, list):
            if any((item.get('uid') == ds_uid) for item in existing):
                print("[SKIP] datasource already exists, uid={0}, name={1}".format(ds_uid, datasource.get('name')))
                return

    result = create_datasource(json.dumps(datasource), grafana_url, http_post_headers, verify_ssl, client_cert, debug)
    print("create datasource: {0}, status: {1}, msg: {2}".format(datasource.get('name'), result[0], result[1]))
