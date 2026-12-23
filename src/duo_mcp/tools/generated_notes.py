"""What each generated changing or restricted Duo tool does or returns, and whether it can be undone.

Appended to the tool description by generated.py. Written against Duo's public Admin API and Auth API documentation.
"""

_GONE = "Duo answers 200 even when the target does not exist."
_ID = "The answer holds the new record; keep its id."
_SECRET = "Secret values in the answer (secret keys, activation links and codes, passcodes) are withheld here (an integration's secret key can be read with duo_retrieve_secret_key; the rest only in the Duo Admin Panel)."
_PEOPLE = "Returns people's data (names, emails, phone numbers)."
_AUTH = "Uses the Auth API: the credentials must belong to an Auth API application, not an Admin API one."
_BULK = "Duo checks the request as a whole; read the answer, do not send the whole request again."

EFFECTS = {
    # ---- subaccounts (MSP accounts)
    "duo_create_subaccounts": "Changes: creates a new subaccount under the parent account. Undo: duo_delete_subaccounts. " + _ID,
    "duo_delete_subaccounts": "Deletes the subaccount with all its users, integrations and settings. NOT recoverable through this API.",
    "duo_set_subaccount_edition": "Changes: the Duo edition of one subaccount, which changes its features and billing. Undo: set the old edition again.",
    "duo_set_subaccount_telephony_credits": "Changes: the telephony credits of one subaccount; extra credits are moved from the parent account. Undo: set the old amount (credits move back to the parent).",
    "duo_set_subaccount_user_limit": "Changes: the hard user limit of one subaccount; at the limit Duo refuses new users and enrollment links there. Undo: send the old limit, or remove it.",
    # ---- users
    "duo_create_user": "Changes: creates a user (or reports a conflict if the username exists). Undo: duo_delete_user. " + _ID,
    "duo_create_multiple_users": "Changes: creates up to 100 users in one request; Duo adds all or none. Undo: duo_send_multiple_users_to_trash or duo_delete_user for each. " + _BULK,
    "duo_restore_multiple_users_from_trash": "Changes: moves up to 100 users out of the Trash back to their previous status; Duo restores all or none. Undo: duo_send_multiple_users_to_trash.",
    "duo_send_multiple_users_to_trash": "Changes: puts the users in the Trash; they cannot authenticate and are deleted for good after 7 days. Undo within 7 days: duo_restore_multiple_users_from_trash.",
    "duo_modify_user": "Changes: username, aliases, full name, status, notes or email of one user (only the fields you send). Setting status to disabled or bypass changes how the user signs in. Undo: send the old values.",
    "duo_delete_user": "Deletes the user and the user's links to phones, tokens and groups; the phones themselves stay and need duo_delete_phone. NOT recoverable through this API. " + _GONE,
    "duo_enroll_user": "Changes: creates the user if needed and emails an enrollment link (single use, expires after valid_secs) to the address given. The link is not returned. Undo: duo_delete_user.",
    "duo_associate_group_with_user": "Changes: adds the user to one group, so the group's policies apply. Undo: duo_disassociate_group_from_user. At most 100 groups per user.",
    "duo_disassociate_group_from_user": "Removes the user from the group; the group's policies stop applying to the user. Undo: associate the group again. " + _GONE,
    "duo_associate_phone_with_user": "Changes: links a phone to the user; that phone can then answer the user's authentications. Undo: duo_disassociate_phone_from_user.",
    "duo_disassociate_phone_from_user": "Removes the link between user and phone; the phone itself stays. Undo: associate it again. " + _GONE,
    "duo_associate_hardware_token_with_user": "Changes: links a hardware token to the user so it can be used to sign in. Undo: duo_disassociate_hardware_token_from_user.",
    "duo_disassociate_hardware_token_from_user": "Removes the link between user and token; the token itself stays. Undo: associate it again. " + _GONE,
    "duo_synchronize_user_from_external_directory": "Changes: starts a directory sync that creates, updates or marks for deletion the named user; the result follows the directory, so the user may be removed. Undo: fix the user in the directory and sync again.",
    "duo_send_verification_push": "Sends a Duo Push to the user's phone now; the user is bothered and must answer. Nothing else changes. Not undoable. The answer holds a push_id: read the outcome with duo_retrieve_verification_push_response.",
    "duo_bulk_user_operations": "Changes: runs up to 50 user operations (create, modify, delete and so on) one after another. Earlier operations stay done if a later one fails, so read the per-operation results; do not send the whole request again. Deletions are not recoverable.",
    # ---- groups
    "duo_create_group": "Changes: creates a group. Undo: duo_delete_group. " + _ID,
    "duo_update_group": "Changes: name, description, status or mobile OTP / push / SMS permissions of one group (only the fields you send). Undo: send the old values.",
    "duo_delete_group": "Deletes the group; its members lose the group's policies and any administrative unit link. Users stay. NOT recoverable through this API.",
    # ---- identity verification
    "duo_start_identity_verification_with_an_access_code": "Changes: starts an identity verification for the user and makes an access code that the user uses at verify.duo.com. The code is withheld from the answer, so this tool cannot hand it over. Undo: duo_cancel_identity_verification.",
    "duo_start_duo_mobile_identity_verification": "Sends a verification request to the user's Duo Mobile devices now. The user is bothered and must complete it. Undo: duo_cancel_identity_verification.",
    "duo_cancel_identity_verification": "Changes: cancels the identity verification in progress for the user. Undo: start a new verification.",
    # ---- phones
    "duo_create_phone": "Changes: creates a phone record (number, type, platform). It belongs to no user until it is associated. Undo: duo_delete_phone. " + _ID,
    "duo_modify_phone": "Changes: number, extension, name, type or platform of one phone (only the fields you send). Undo: send the old values.",
    "duo_delete_phone": "Deletes the phone and removes it from every user. NOT recoverable through this API.",
    "duo_set_quarantine_status": "Changes: quarantines a phone (it can no longer authenticate) or restores it. Undo: send the opposite status.",
    "duo_create_activation_code": "Changes: makes a new Duo Mobile activation code for the phone; a code made earlier stops working. The link, barcode and message that carry the code are withheld from the answer; use duo_send_activation_code_via_sms to deliver it. Not undoable (make another).",
    "duo_send_activation_code_via_sms": "Sends the user's phone an SMS with a new Duo Mobile activation link (and optionally an install link). Costs telephony credits. Any earlier code stops working. Not undoable.",
    "duo_send_installation_url_via_sms": "Sends an SMS with the Duo Mobile install link to the phone. Costs telephony credits. Not undoable.",
    "duo_send_passcodes_via_sms": "Sends the phone one SMS with a new batch of passcodes; earlier SMS passcodes of that phone stop working. Costs telephony credits. Not undoable. The passcodes are not returned.",
    # ---- hardware tokens
    "duo_create_hardware_token": "Changes: adds a hardware token (type, serial and, for HOTP tokens, its secret) to Duo. Undo: duo_delete_hardware_token. " + _ID,
    "duo_delete_hardware_token": "Deletes the token and removes it from its users. NOT recoverable through this API.",
    "duo_resync_hardware_token": "Changes: resynchronizes the counter of one HOTP or D100 token from three consecutive codes. Not undoable, but a repeat with fresh codes is harmless.",
    # ---- credentials, devices
    "duo_delete_webauthn_credential": "Deletes the WebAuthn credential (security key or passkey) of a user or administrator; that person can no longer sign in with it. NOT recoverable; it must be registered again.",
    "duo_delete_desktop_authenticator": "Deletes the desktop authenticator of a user; the user must register it again. NOT recoverable through this API.",
    "duo_create_shared_device_authentication_configuration": "Changes: creates a shared device authentication configuration (management integrations and user groups). Undo: duo_delete_shared_device_authentication_configuration. " + _ID,
    "duo_update_shared_device_authentication_configuration": "Changes: the management integrations and groups of one shared device authentication configuration; the lists you send replace the old ones. Undo: send the old lists.",
    "duo_delete_shared_device_authentication_configuration": "Deletes the shared device authentication configuration. Recoverable only by creating a new one (new key).",
    "duo_delete_bypass_code": "Deletes the bypass code; the user can no longer sign in with it. NOT recoverable (the code value is unknown to this server).",
    # ---- integrations (applications)
    "duo_create_integration": "Changes: creates an application integration; Duo makes its keys. " + _SECRET + " The secret key is withheld here; read it with duo_retrieve_secret_key. Undo: duo_delete_integration. " + _ID,
    "duo_modify_integration": "Changes: name, notes, greeting, group access, policy or (Admin API integrations) permissions of one integration. Passing reset_secret_key invalidates the old secret key at once and breaks everything that uses it; the new key is withheld. Other fields: send the old values to undo.",
    "duo_delete_integration": "Deletes the integration; every application using its keys stops authenticating. NOT recoverable through this API.",
    "duo_create_integration_legacy_v2": "Changes: creates an application integration (legacy v2). " + _SECRET + " Undo: duo_delete_integration_legacy_v2. " + _ID,
    "duo_modify_integration_legacy_v2": "Changes: name, notes, greeting, groups or permissions of one integration (legacy v2). reset_secret_key breaks everything using the old key; the new key is withheld. Other fields: send the old values to undo.",
    "duo_delete_integration_legacy_v2": "Deletes the integration (legacy v2); every application using its keys stops authenticating. NOT recoverable through this API.",
    # ---- policies
    "duo_create_policy": "Changes: creates a custom policy; it applies nowhere until duo_update_policy assigns it. Undo: duo_delete_policy. " + _ID,
    "duo_update_policy": "Changes: the settings and where one policy applies (applications, groups). Sections you leave out stay; a section sent as empty is removed. Can weaken or tighten sign-in rules for many users at once. Undo: send the old sections.",
    "duo_delete_policy": "Deletes the custom policy and every place it was applied. Immediate and NOT recoverable.",
    "duo_copy_policy": "Changes: makes new custom policies with the same settings as one policy, applied nowhere. Undo: duo_delete_policy on each new key.",
    "duo_update_policies": "Changes: sets policy sections on ALL policies, or on the listed policy keys. Can weaken or tighten sign-in rules everywhere at once. Undo: send the old sections (read them first).",
    # ---- devices
    "duo_block_devices": "Changes: blocks the listed devices from every application whose policy needs device registration. Undo: duo_unblock_devices.",
    "duo_unblock_devices": "Changes: unblocks the devices; their old registration data returns. Undo: duo_block_devices.",
    "duo_block_device_by_id": "Changes: blocks one device from every application whose policy needs device registration. Undo: duo_unblock_device_by_id.",
    "duo_unblock_device_by_id": "Changes: unblocks one device; its old registration data returns. Undo: duo_block_device_by_id.",
    # ---- passport, administrators
    "duo_modify_passport_configuration": "Changes: turns Duo Passport on or off and sets its groups. Undo: send the old values.",
    "duo_create_administrator": "Changes: creates an administrator who can sign in to the Duo Admin Panel with the given role. Undo: duo_delete_administrator. " + _ID,
    "duo_modify_administrator": "Changes: name, phone, role, status, units or other settings of one administrator (only the fields you send). Can give or take away Admin Panel access. Undo: send the old values.",
    "duo_delete_administrator": "Deletes the administrator, who loses all Admin Panel access. NOT recoverable through this API; directory-synced administrators cannot be deleted here.",
    "duo_reset_administrator_authentication_attempts": "Changes: clears the failed sign-in counter of the administrator and re-enables an administrator locked out by it. Not undoable.",
    "duo_clear_administrator_expiration": "Changes: ends the inactivity expiry of the administrator and restores the earlier status. Not undoable.",
    "duo_email_activation_link_to_administrator_pending_activation": "Emails the current activation link to the pending administrator. Not undoable (the email is sent).",
    "duo_delete_activation_link_from_administrator_pending_activation": "Invalidates the pending administrator's current activation link. Undo: duo_create_activation_link_for_administrator_pending_activation (a new link).",
    "duo_create_activation_link_for_administrator_pending_activation": "Changes: makes an activation link for the pending administrator; it works for whoever has it. The link is withheld from the answer; use duo_email_activation_link_to_administrator_pending_activation to deliver it. Undo: duo_delete_activation_link_from_administrator_pending_activation.",
    "duo_create_administrator_activation_link": "Changes: creates a pending administrator for the email address and a link that opens the form to set up the account. The link is withheld; email it with duo_email_activation_link_to_administrator_pending_activation. Undo: duo_delete_pending_administrator_activation. " + _ID,
    "duo_delete_pending_administrator_activation": "Deletes the pending administrator activation and its link. Recoverable only by creating a new activation.",
    "duo_synchronize_admin_from_directory": "Changes: starts a directory sync that creates, updates or marks for deletion the administrator with the given email; the result follows the directory. Undo: fix it in the directory and sync again.",
    "duo_modify_admin_external_password_management_status_or_password": "Changes: switches external password management on or off for an administrator, or sets that administrator's password (the password you send is not echoed). Can lock the person out. Undo: set the old status; a password cannot be read back.",
    "duo_restrict_administrator_authentication_factors": "Changes: which second factors administrators may use to sign in to the Admin Panel; every factor not set to true is switched off. Can lock administrators out. Undo: send the old set (read it first).",
    # ---- administrative units
    "duo_add_administrative_unit": "Changes: creates an administrative unit with the given administrators, groups and integrations. Undo: duo_delete_administrative_unit. " + _ID,
    "duo_modify_administrative_unit": "Changes: name, description and the administrators, groups and integrations of one administrative unit; lists you send replace the old ones. Undo: send the old values.",
    "duo_delete_administrative_unit": "Deletes the administrative unit; its administrators lose that scope. Recoverable only by creating a new unit (new id).",
    "duo_add_administrator_to_administrative_unit": "Changes: assigns the administrator to the unit, limiting what they can see. Undo: duo_remove_administrator_from_administrative_unit.",
    "duo_remove_administrator_from_administrative_unit": "Changes: unassigns the administrator from the unit. If it was their only unit and they are restricted by units, they see no users or integrations. Undo: add them again.",
    "duo_add_group_to_administrative_unit": "Changes: puts the group in the unit's scope. Undo: duo_remove_group_from_administrative_unit.",
    "duo_remove_group_from_administrative_unit": "Changes: takes the group out of the unit's scope. Undo: duo_add_group_to_administrative_unit.",
    "duo_add_integration_to_administrative_unit": "Changes: puts the integration in the unit's scope. Undo: duo_remove_integration_from_administrative_unit.",
    "duo_remove_integration_from_administrative_unit": "Changes: takes the integration out of the unit's scope. Undo: duo_add_integration_to_administrative_unit.",
    # ---- settings, branding
    "duo_modify_settings": "Changes: global Duo settings (only the fields you send), such as lockout, SMS and telephony limits, user manager and messages. Affects every user. Undo: send the old values (read them first).",
    "duo_modify_logo": "Changes: replaces the logo shown in the Duo prompt and sent to Duo Mobile at enrollment; enrolled devices keep the old logo until re-activated. Undo: send the old logo or duo_delete_logo.",
    "duo_delete_logo": "Removes the custom logo from the Duo prompt and future activations. Recoverable only by uploading the logo again.",
    "duo_modify_live_custom_branding": "Changes: the live custom branding that every user sees. Undo: send the old values (read them first).",
    "duo_modify_draft_custom_branding": "Changes: the draft custom branding only; users do not see it until it is published. Undo: send the old values.",
    "duo_add_draft_custom_branding_user_by_id": "Changes: adds the user to the testers who see the draft branding. Undo: duo_remove_draft_custom_branding_user_by_id.",
    "duo_remove_draft_custom_branding_user_by_id": "Changes: removes the user from the testers of the draft branding. Undo: duo_add_draft_custom_branding_user_by_id.",
    "duo_publish_draft_custom_branding_as_live_custom_branding": "Changes: replaces the live branding with the draft for ALL users and then deletes the draft. The old live branding is lost; read it first if you may need it.",
    "duo_modify_custom_messaging": "Changes: the custom messages users see in the Universal Prompt. Undo: send the old values (read them first).",
    # ---- Auth API
    "duo_auth_enroll": "Changes: creates the user in Duo and starts an enrollment; the activation link, barcode and code are withheld from the answer. Undo: duo_delete_user. " + _AUTH,
    "duo_auth_enroll_status": "Reads whether the user has finished the enrollment started with the activation code you give; nothing is changed (sent as POST). " + _AUTH,
    "duo_auth_preauth": "Reads whether the user may sign in and which factors and devices are available; nothing is changed (sent as POST). Device numbers are masked by Duo. Enrollment links are withheld. " + _AUTH,
    "duo_auth_auth": "Signs a user in with a second factor: sends a push or phone call now, checks a passcode, or sends SMS passcodes. The user is bothered; a wrong passcode counts toward lockout. Not undoable. Use async=1 to get a txid and read it with duo_auth_auth_status. Any remember-me token is withheld. " + _AUTH,
    "duo_auth_auth_status": "Reads the state of an asynchronous sign-in started with duo_auth_auth (txid). Tokens are withheld. " + _AUTH,
    # ---- restricted reads
    "duo_retrieve_users": _PEOPLE + " " + "Pages with limit and offset.",
    "duo_retrieve_user_by_id": _PEOPLE,
    "duo_retrieve_bypass_codes_by_user_id": "Returns the bypass codes' ids, creation and expiry only; the code values are never returned.",
    "duo_retrieve_bypass_codes": "Returns the bypass codes' ids, owners, creation and expiry only; the code values are never returned.",
    "duo_retrieve_bypass_code_by_id": "Returns one bypass code's id, owner, creation and expiry only; the code value is never returned.",
    "duo_retrieve_phones": "Returns phone numbers and the users they belong to. " + _PEOPLE,
    "duo_retrieve_phone_by_id": "Returns the phone number and its users. " + _PEOPLE,
    "duo_retrieve_phones_by_user_id": "Returns the user's phone numbers. " + _PEOPLE,
    "duo_retrieve_integrations": "Returns applications, their access settings and SSO settings. Secret keys are withheld.",
    "duo_retrieve_integration_by_integration_key": "Returns one application with its access and SSO settings. The secret key is withheld.",
    "duo_retrieve_integrations_legacy_v2": "Returns applications (legacy v2) and their settings. Secret keys are withheld.",
    "duo_retrieve_integration_by_integration_key_legacy_v2": "Returns one application (legacy v2). The secret key is withheld.",
    "duo_retrieve_administrators": "Returns administrators with names, emails and phone numbers. " + _PEOPLE,
    "duo_retrieve_administrator_by_id": "Returns one administrator with name, email and phone. " + _PEOPLE,
    "duo_retrieve_pending_administrator_activations": "Returns pending administrators' emails and expiry. Activation links are withheld.",
    "duo_authentication_logs": "Returns sign-in events with user names, emails, IP addresses, locations and devices. " + _PEOPLE + " Pages with next_offset (give the value from the previous answer).",
    "duo_authorization_logs": "Returns authorization events with user names and IP addresses. Pages with next_offset.",
    "duo_activity_logs": "Returns user and administrator activity events with names and IP addresses. Pages with next_offset.",
    "duo_administrator_logs": "Returns administrator actions with names and details. Returns at most 1000 rows after mintime (seconds).",
    "duo_telephony_logs": "Returns phone calls and SMS sent by Duo with phone numbers and cost. " + _PEOPLE,
    "duo_offline_enrollment_logs": "Returns offline-access enrollment events with user names. Returns at most 1000 rows after mintime (seconds).",
    "duo_retrieve_events": "Returns Trust Monitor security events with user names, IP addresses and locations.",
    "duo_retrieve_endpoints": "Returns endpoints with device names, owners and addresses.",
    "duo_retrieve_registered_devices": "Returns registered devices with their owners.",
    "duo_retrieve_blocked_devices": "Returns blocked devices with their owners.",
}

# changes go through the strict client path: sent once, no redirects, only a clear {"stat": "OK"} confirms
WRITE_KWARGS = {"strict_write": True}

NEVER_SERVED = frozenset()

# Tools that return a secret in plain text. Only their own answer carries it; every other tool withholds these fields.
PLAIN_SECRET_TOOLS = frozenset({
    "duo_create_bypass_codes_for_user", "duo_retrieve_secret_key",
    "duo_retrieve_client_secret_for_an_oauth_integration", "duo_reset_client_secret_for_an_oauth_integration",
    "duo_retrieve_client_secret_for_an_oidc_integration", "duo_reset_client_secret_for_an_oidc_integration",
    "duo_retrieve_client_secret_for_an_oauth_integration_legacy_v2", "duo_reset_client_secret_for_an_oauth_integration_legacy_v2",
    "duo_retrieve_client_secret_for_an_oidc_integration_legacy_v2", "duo_reset_client_secret_for_an_oidc_integration_legacy_v2",
})

_WHAT = {
    "duo_create_bypass_codes_for_user": "the new bypass codes of a user (each lets that person sign in without a second factor). Makes new codes and, unless preserve_existing is true, deletes the user's existing ones",
    "duo_retrieve_secret_key": "the secret key (skey) of one application integration. Nothing is changed",
    "duo_retrieve_client_secret_for_an_oauth_integration": "the client secret of one OAuth client-credentials integration. Nothing is changed",
    "duo_reset_client_secret_for_an_oauth_integration": "the new client secret of one OAuth client-credentials integration. Resets it, so the old secret stops working at once",
    "duo_retrieve_client_secret_for_an_oidc_integration": "the client secret of one OIDC integration. Nothing is changed",
    "duo_reset_client_secret_for_an_oidc_integration": "the new client secret of one OIDC integration. Resets it, so the old secret stops working at once",
}
_WHAT.update({k + "_legacy_v2": v + " (legacy v2 endpoint)" for k, v in list(_WHAT.items()) if k != "duo_create_bypass_codes_for_user" and k != "duo_retrieve_secret_key"})


def describe(op):
    what = _WHAT.get(op["name"])
    if what:
        return "Returns a password / secret in plain text: " + what + "."
    return op["summary"]


EFFECTS.update({
    "duo_create_bypass_codes_for_user": "Undo: duo_delete_bypass_code for each new code; deleted old codes cannot be brought back. The codes are shown only in this answer and not stored by this server. Duo adds a new batch each call, so do not repeat it before checking.",
    "duo_retrieve_secret_key": "Needs the 'Grant applications' permission; does not work for SSO integrations. The key is not logged or kept by this server.",
    "duo_reset_client_secret_for_an_oauth_integration": "Not undoable. Everything using the old secret breaks until it gets the new one, which is shown only in this answer.",
    "duo_reset_client_secret_for_an_oidc_integration": "Not undoable. Everything using the old secret breaks until it gets the new one, which is shown only in this answer.",
    "duo_reset_client_secret_for_an_oauth_integration_legacy_v2": "Not undoable. Everything using the old secret breaks until it gets the new one, which is shown only in this answer.",
    "duo_reset_client_secret_for_an_oidc_integration_legacy_v2": "Not undoable. Everything using the old secret breaks until it gets the new one, which is shown only in this answer.",
    **{k: "Needs the 'Grant applications' permission. The secret is not logged or kept by this server." for k in (
        "duo_retrieve_client_secret_for_an_oauth_integration", "duo_retrieve_client_secret_for_an_oidc_integration",
        "duo_retrieve_client_secret_for_an_oauth_integration_legacy_v2", "duo_retrieve_client_secret_for_an_oidc_integration_legacy_v2")},
})
