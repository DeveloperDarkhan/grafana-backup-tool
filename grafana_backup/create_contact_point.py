import json
import os
import copy
from packaging import version
from grafana_backup.dashboardApi import (
    create_contact_point,
    get_grafana_version,
    search_contact_points,
    delete_contact_point,
    send_grafana_post,
)


def main(args, settings, file_path):
    grafana_url = settings.get('GRAFANA_URL')
    http_post_headers = settings.get('HTTP_POST_HEADERS')
    http_get_headers = settings.get('HTTP_GET_HEADERS')
    verify_ssl = settings.get('VERIFY_SSL')
    client_cert = settings.get('CLIENT_CERT')
    debug = settings.get('DEBUG')

    try:
        grafana_version = get_grafana_version(grafana_url, verify_ssl, http_get_headers)
    except KeyError as error:
        if not grafana_version:
            raise Exception("Grafana version is not set.") from error

    minimum_version = version.parse('9.4.0')

    if minimum_version <= grafana_version:
        with open(file_path, 'r') as f:
            data = f.read()

        # Fetch current contact points
        status_code, current_list = search_contact_points(
            grafana_url, http_get_headers, verify_ssl, client_cert, debug
        )
        existing_contact_points = []
        existing_by_uid = {}
        if status_code == 200 and isinstance(current_list, list):
            for ecp in current_list:
                uid = ecp.get("uid")
                if uid:
                    existing_contact_points.append(uid)
                    existing_by_uid[uid] = ecp

        contact_points = json.loads(data)

        # Settings from env
        force_recreate = os.getenv('ALERTING_FORCE_UI_RECREATE', 'false').lower() == 'true'
        no_prov_fallback = os.getenv('ALERTING_NO_PROVISIONING_FALLBACK', 'false').lower() == 'true'
        overwrite = os.getenv('CONTACT_POINT_OVERWRITE', os.getenv('ALERTING_OVERWRITE', 'true')).lower() == 'true'
        secrets_path = os.getenv('CONTACT_POINT_SECRETS_JSON', os.getenv('ALERTING_SECRETS_JSON', ''))
        secrets = {}
        if secrets_path:
            try:
                with open(secrets_path, 'r', encoding='utf-8') as sf:
                    secrets = json.load(sf)
            except Exception as e:
                print("[WARN] Failed to load secrets file {0}: {1}".format(secrets_path, e))

        # Header to disable provenance so created resources are UI-editable
        prov_headers = copy.deepcopy(http_post_headers)
        prov_headers['X-Disable-Provenance'] = 'true'

        def build_min_payload(cp):
            payload = {
                'name': cp.get('name'),
                'disableResolveMessage': bool(cp.get('disableResolveMessage', False)),
                'receivers': []
            }
            name = payload['name']
            for recv in cp.get('receivers', []):
                r_type = recv.get('type')
                new_recv = {
                    'type': r_type,
                    'settings': copy.deepcopy(recv.get('settings', {}))
                }
                secure_fields = recv.get('secureFields') or {}
                if secure_fields:
                    secrets_for_cp = secrets.get(name, {}) if isinstance(secrets, dict) else {}
                    secrets_for_type = secrets_for_cp.get(r_type, {}) if isinstance(secrets_for_cp, dict) else {}
                    secure_settings = {}
                    missing = []
                    for key, present in secure_fields.items():
                        if present:
                            if key in secrets_for_type:
                                secure_settings[key] = secrets_for_type[key]
                            else:
                                missing.append(key)
                    if missing:
                        print("[WARN] '{0}' ({1}): missing secrets for keys {2} — skipping this receiver".format(name, r_type, missing))
                        continue
                    if secure_settings:
                        new_recv['secureSettings'] = secure_settings
                payload['receivers'].append(new_recv)
            return payload

        base_url = '{0}/api/v1/provisioning/contact-points'.format(grafana_url)
        post_url = base_url + ('?overwrite=true' if overwrite else '')

        for cp in contact_points:
            uid = cp.get('uid')
            name = cp.get('name')
            payload = build_min_payload(cp)
            if not payload['receivers']:
                print("[INFO] '{0}': no valid receivers after filtering (secrets?), skipping".format(name))
                continue

            if uid in existing_contact_points and (force_recreate or existing_by_uid.get(uid, {}).get('provenance')):
                # delete then create with disable-provenance
                print("[INFO] Recreate contact point {0} -> UI-editable".format(uid))
                del_status = delete_contact_point(uid, grafana_url, http_post_headers, verify_ssl, client_cert, debug)
                if int(del_status) not in (200, 202, 204):
                    print("[WARN] Delete failed status={0}".format(del_status))
                    if no_prov_fallback:
                        print("[INFO] Skipping due to no provisioning fallback")
                        continue

            res = send_grafana_post(post_url, json.dumps(payload), prov_headers, verify_ssl, client_cert, debug)
            if res[0] < 400:
                print("[OK] Created/updated editable contact point '{0}' (uid={1})".format(name, uid))
            else:
                print("[ERROR] POST contact-point '{0}' -> {1}: {2}".format(name, res[0], res[1]))
    else:
        print("Unable to create contact points, requires Grafana version {0} or above. Current version is {1}".format(minimum_version, grafana_version))
