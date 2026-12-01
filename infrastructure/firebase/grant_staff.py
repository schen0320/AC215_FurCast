"""Grant or revoke staff access for a verified Firebase account by UID."""

import argparse

import firebase_admin
from firebase_admin import auth


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", required=True)
    cli.add_argument("--uid", required=True)
    cli.add_argument("action", choices=["grant", "revoke"])
    cli.add_argument("--confirm-verified-email", action="store_true",
                     help="Mark the email verified after independently confirming account ownership")
    args = cli.parse_args()
    app = firebase_admin.initialize_app(options={"projectId": args.project})
    user = auth.get_user(args.uid, app=app)
    claims = dict(user.custom_claims or {})
    if args.action == "grant":
        if args.confirm_verified_email and not user.disabled and not user.email_verified:
            user = auth.update_user(args.uid, email_verified=True, app=app)
        if not user.email_verified or user.disabled:
            cli.error("The account must be enabled and its email must already be verified")
        claims["staff"] = True
    else:
        claims.pop("staff", None)
    auth.set_custom_user_claims(args.uid, claims, app=app)
    auth.revoke_refresh_tokens(args.uid, app=app)
    print(f"Staff access {args.action} completed for {args.uid}. Sign in again to refresh permissions.")


if __name__ == "__main__":
    main()
