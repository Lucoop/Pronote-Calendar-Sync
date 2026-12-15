"""Connexion ÉduConnect à jour pour pronotepy.

pronotepy 2.15.7 envoie l'identifiant et le mot de passe directement à la
première page d'ÉduConnect. Depuis, ÉduConnect (Shibboleth) affiche d'abord une
page intermédiaire (test du stockage local, envoyée par JavaScript) puis le
formulaire de connexion, qui exige un jeton csrf_token. Sans ça, ÉduConnect
refuse et l'élève voit « Identifiant ou mot de passe incorrect ».

`install()` remplace la fonction de pronotepy par celle-ci pour tous les ENT
qui passent par ÉduConnect.
"""
import logging
from urllib.parse import urljoin

log = logging.getLogger("cloche.educonnect")

_installed = False


def _fields(form):
    return {i["name"]: i.get("value", "") for i in form.find_all("input") if i.get("name")}


def educonnect(session, username, password, url, exceptions=True, **opts):
    from bs4 import BeautifulSoup
    from pronotepy.ent.generic_func import HEADERS
    from pronotepy.exceptions import ENTLoginError

    def fail(message):
        if exceptions:
            raise ENTLoginError(message)
        return None

    if not url:
        return fail("Missing url attribute")
    response = session.get(url, headers=HEADERS)

    # Pages intermédiaires de Shibboleth (normalement envoyées par JavaScript).
    for _ in range(3):
        soup = BeautifulSoup(response.text, "html.parser")
        if soup.find("input", {"name": "j_username"}):
            break
        marker = soup.find("input", {"name": "shib_idp_ls_supported"})
        form = marker.find_parent("form") if marker else None
        if not form:
            break
        data = _fields(form)
        data["shib_idp_ls_supported"] = "true"
        response = session.post(urljoin(response.url, form.get("action", "")), headers=HEADERS, data=data)

    soup = BeautifulSoup(response.text, "html.parser")
    user_field = soup.find("input", {"name": "j_username"})
    form = user_field.find_parent("form") if user_field else None
    if not form:
        return fail("EduConnect : formulaire de connexion introuvable")
    payload = {k: v for k, v in _fields(form).items() if k == "csrf_token"}
    payload.update(j_username=username, j_password=password, _eventId_proceed="")
    response = session.post(urljoin(response.url, form.get("action", "")), headers=HEADERS, data=payload)

    # Après la connexion : d'autres pages intermédiaires (stockage local de la
    # session, consentement…) avant la réponse SAML renvoyée à l'ENT.
    for _ in range(5):
        soup = BeautifulSoup(response.text, "html.parser")
        saml = soup.find("input", {"name": "SAMLResponse"})
        if saml:
            form = saml.find_parent("form")
            data = {"SAMLResponse": saml.get("value")}
            relay = soup.find("input", {"name": "RelayState"})
            if relay:
                data["RelayState"] = relay.get("value")
            return session.post(urljoin(response.url, form.get("action", "")), headers=HEADERS, data=data)
        if soup.find("input", {"name": "j_username"}):
            return fail("Fail to connect with EduConnect : probably wrong login information")
        form = next((f for f in soup.find_all("form")
                     if f.find("input", {"name": "csrf_token"}) or f.find("input", {"name": "shib_idp_ls_supported"})), None)
        if not form:
            break
        data = _fields(form)
        log.info("EduConnect : page intermédiaire (%s)", ", ".join(sorted(data)))
        if "shib_idp_ls_supported" in data:
            data["shib_idp_ls_supported"] = "true"
        data.setdefault("_eventId_proceed", "")
        response = session.post(urljoin(response.url, form.get("action", "")), headers=HEADERS, data=data)
    return fail("Fail to connect with EduConnect : no SAML response")


def install():
    """Remplace la connexion ÉduConnect de pronotepy et coupe ses journaux de
    débogage (ils écrivent l'identifiant de l'élève)."""
    global _installed
    if _installed:
        return
    from pronotepy.ent import complex_ent, generic_func

    generic_func._educonnect = educonnect
    if hasattr(complex_ent, "_educonnect"):
        complex_ent._educonnect = educonnect
    for name in ("pronotepy", "pronotepy.ent.generic_func", "pronotepy.ent.complex_ent"):
        logging.getLogger(name).setLevel(logging.WARNING)
    _installed = True
