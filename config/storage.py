"""Where uploaded files (listing photos) are stored.

With R2 settings in the environment, photos go to a Cloudflare R2 bucket through
its S3-compatible API. Without them (local work and tests), they stay on disk.
"""


def r2_storage(env):
    """Return Django STORAGES["default"] for Cloudflare R2, or None if R2 isn't configured.

    ``env`` is a mapping such as ``os.environ``. Needed: R2_ACCOUNT_ID, R2_BUCKET,
    R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY. Optional: R2_PUBLIC_DOMAIN, a domain
    connected to the bucket (e.g. campuscart-media.treez.tech). Without it, photos are
    served through signed links that expire after an hour, so the bucket can stay private.
    """
    account, bucket = env.get("R2_ACCOUNT_ID", ""), env.get("R2_BUCKET", "")
    key, secret = env.get("R2_ACCESS_KEY_ID", ""), env.get("R2_SECRET_ACCESS_KEY", "")
    if not (account and bucket and key and secret):
        return None
    public_domain = env.get("R2_PUBLIC_DOMAIN", "").strip().removeprefix("https://").strip("/")
    options = {
        "bucket_name": bucket,
        "endpoint_url": f"https://{account}.r2.cloudflarestorage.com",
        "access_key": key,
        "secret_key": secret,
        "region_name": "auto",
        "signature_version": "s3v4",
        "default_acl": None,
        "file_overwrite": False,
        # Photo names are unique, so browsers and Cloudflare may cache them for a long time.
        "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
    }
    if public_domain:
        options.update({"custom_domain": public_domain, "url_protocol": "https:", "querystring_auth": False})
    else:
        options.update({"querystring_auth": True, "querystring_expire": 3600})
    return {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": options}
