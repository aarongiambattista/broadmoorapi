"""
Utility script to generate VAPID public and private keys for Web Push.
Run with: python generate_vapid_keys.py
"""
from pywebpush import WebPusher

try:
    import base64
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization

    # Generate elliptic curve key pair for ES256 / P-256
    private_key = ec.generate_private_key(ec.SECP256R1())
    
    # Export private key in raw bytes -> base64url
    private_numbers = private_key.private_numbers()
    private_raw = private_numbers.private_value.to_bytes(32, byteorder="big")
    b64_private = base64.urlsafe_b64encode(private_raw).decode('utf-8').rstrip('=')

    # Export uncompressed public key (0x04 || X || Y) -> base64url
    public_numbers = private_key.public_key().public_numbers()
    public_raw = b'\x04' + public_numbers.x.to_bytes(32, byteorder="big") + public_numbers.y.to_bytes(32, byteorder="big")
    b64_public = base64.urlsafe_b64encode(public_raw).decode('utf-8').rstrip('=')

    print("\n--- NEW VAPID KEYS GENERATED ---")
    print(f"VAPID_PUBLIC_KEY={b64_public}")
    print(f"VAPID_PRIVATE_KEY={b64_private}")
    print("VAPID_CLAIMS_SUB=mailto:admin@broadmoorweather.giambattista.io")
    print("--------------------------------\n")
    print("Add these to your Azure Function App Settings or local local.settings.json file.")
except Exception as e:
    print(f"Error generating keys: {e}")
