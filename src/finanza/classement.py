"""Classement des opérations : un catalogue de catégories détaillées, et de quoi les reconnaître dans le libellé de la banque.

- Rien n'est imposé : une catégorie du catalogue n'entre dans la liste de l'utilisateur que lorsqu'une opération en a besoin, rangée sous
  l'une des siennes (« Bars et cafés » sous « Loisirs »), dont le budget compte toujours l'ensemble.
- Le libellé dit d'abord ce qu'est l'opération (paiement, virement, prélèvement, retrait, frais, remboursement), puis qui est en face.
- Tout se fait sur ce PC, sans internet et sans IA. Un doute reste un doute : l'opération attend d'être classée."""
from __future__ import annotations

import re
from typing import Iterable, NamedTuple, Optional

from .commerces import PAYERS, SHOPS, WORDS
from .prenoms import PRENOMS
from .recurrents import party
from .releves import norm


class Item(NamedTuple):
    key: str
    name: str
    kind: str
    icon: str
    homes: tuple                      # groupes où la ranger, le premier présent l'emporte
    names: frozenset                  # autres noms d'une catégorie de l'utilisateur qui désigne déjà la même chose
    hint: str                         # ce qu'elle contient, en quelques mots (lu par l'IA locale)


GROUPS = {"courses": ("courses", "alimentation", "nourriture"), "restaurants": ("restaurants", "restaurant", "resto", "restos"), "loisirs": ("loisirs", "loisir", "plaisir", "plaisirs", "sorties"),
          "transports": ("transports", "transport", "deplacements", "voiture", "auto", "vehicule"), "logement": ("logement", "maison", "habitation"), "abonnements": ("abonnements", "abonnement"),
          "sante": ("sante",), "shopping": ("shopping", "achats"), "impots": ("impots et taxes", "impots", "taxes"), "divers": ("divers", "autres", "autre", "autres depenses"),
          "revenus": ("autres revenus", "revenus", "revenu"), "internes": ("virements internes", "mouvements internes"), "epargne": ("epargne", "epargne interne", "placements")}
_D, _R, _I = "depense", "revenu", "interne"
_LIST = (
    ("supermarche", "Supermarché", _D, "cart", "courses", "supermarches|supermarche", "supermarché, épicerie, drive"),
    ("boulangerie", "Boulangerie et pâtisserie", _D, "bread", "courses", "boulangerie|boulangeries", "boulangerie, pâtisserie, chocolatier"),
    ("marche", "Marché et petits commerces", _D, "basket", "courses", "marche|epicerie", "boucherie, primeur, fromager, caviste, marché"),
    ("distributeur", "Distributeurs automatiques", _D, "box", "restaurants courses loisirs", "", "machine à café ou à snacks"),
    ("cantine", "Cantine", _D, "fork", "restaurants courses", "cantine|repas", "cantine, restaurant d'entreprise ou universitaire"),
    ("restaurant", "Restaurants", _D, "fork", "restaurants loisirs courses", "restaurants|restaurant|resto|restos", "restaurant, brasserie, pizzeria"),
    ("rapide", "Restauration rapide", _D, "burger", "restaurants loisirs courses", "fast food|fast foods", "burger, kebab, sandwich, glacier"),
    ("livraison", "Livraison de repas", _D, "bag", "restaurants loisirs courses", "livraison", "repas livrés à domicile"),
    ("bar", "Bars et cafés", _D, "cup", "restaurants loisirs", "bars|bar|cafe|cafes", "bar, café, pub, discothèque"),
    ("cinema", "Cinéma et spectacles", _D, "film", "loisirs", "cinema|spectacles", "cinéma, concert, théâtre, musée"),
    ("sortie", "Sorties et activités", _D, "ticket", "loisirs", "activites", "parc d'attractions, bowling, zoo, escape game"),
    ("jeux", "Jeux vidéo", _D, "pad", "loisirs", "jeux|jeu video", "jeux vidéo, consoles"),
    ("sport", "Sport", _D, "dumbbell", "loisirs sante", "sport|sports", "salle de sport, club, piscine, ski"),
    ("voyage", "Voyages et hôtels", _D, "bed", "loisirs", "voyages|voyage|vacances|hotels", "hôtel, camping, location de vacances, agence de voyages"),
    ("livres", "Livres et musique", _D, "book", "loisirs shopping", "livres|culture|musique", "librairie, disquaire, instruments"),
    ("hasard", "Jeux d'argent", _D, "dice", "loisirs divers", "paris sportifs", "loterie, paris sportifs, casino"),
    ("tabac", "Tabac et presse", _D, "smoke", "loisirs courses divers", "tabac|cigarettes", "bureau de tabac, cigarette électronique, point presse"),
    ("carburant", "Carburant", _D, "fuel", "transports", "essence|carburant|carburants|gasoil", "station-service"),
    ("recharge", "Recharge électrique", _D, "plug", "transports", "", "borne de recharge pour voiture"),
    ("peage", "Péage", _D, "road", "transports", "peage|peages", "autoroute, télépéage"),
    ("parking", "Parking", _D, "parking", "transports", "parking|parkings|stationnement", "parking, stationnement"),
    ("train", "Train et car", _D, "train", "transports", "train|trains", "billets de train ou de car longue distance"),
    ("commun", "Transports en commun", _D, "bus", "transports", "bus|metro", "bus, métro, tramway"),
    ("taxi", "Taxi et VTC", _D, "car", "transports", "taxi|taxis|vtc", "taxi, voiture avec chauffeur"),
    ("location", "Location et covoiturage", _D, "key", "transports", "covoiturage", "location de voiture, covoiturage, trottinette"),
    ("avion", "Avion", _D, "plane", "loisirs transports", "avion", "compagnie aérienne, aéroport"),
    ("garage", "Entretien du véhicule", _D, "tool", "transports", "garage|entretien voiture", "garage, pneus, contrôle technique, lavage, vélo"),
    ("loyer", "Loyer", _D, "home", "logement", "loyer|loyers", "loyer, agence immobilière, bailleur"),
    ("pretimmo", "Prêt immobilier", _D, "home", "logement", "pret immobilier|credit immobilier|pret maison", "remboursement du prêt de la maison"),
    ("energie", "Électricité et gaz", _D, "bolt", "logement", "energie|electricite|electricite et gaz", "fournisseur d'électricité ou de gaz"),
    ("eau", "Eau", _D, "drop", "logement", "eau", "service des eaux"),
    ("charges", "Charges et syndic", _D, "home", "logement", "charges|syndic", "copropriété, syndic"),
    ("travaux", "Bricolage et jardin", _D, "tool", "logement shopping", "bricolage|travaux|jardin", "magasin de bricolage, jardinerie, artisan"),
    ("meubles", "Meubles et décoration", _D, "sofa", "logement shopping", "meubles|decoration|ameublement", "meubles, literie, décoration"),
    ("assurance", "Assurances", _D, "umbrella", "abonnements logement divers", "assurances|assurance", "assurance auto, habitation, téléphone"),
    ("telecom", "Internet et mobile", _D, "device", "abonnements logement", "telephone|internet|telephonie|mobile", "opérateur mobile, box internet"),
    ("media", "Vidéo et musique", _D, "play", "abonnements loisirs", "streaming", "film, série ou musique en abonnement"),
    ("logiciel", "Logiciels et services en ligne", _D, "cloud", "abonnements divers", "logiciels|applications", "application, stockage en ligne, IA, rencontre"),
    ("journaux", "Presse et magazines", _D, "news", "abonnements loisirs", "presse|journaux", "journal ou magazine en abonnement"),
    ("pharmacie", "Pharmacie", _D, "pill", "sante", "pharmacie", "pharmacie, parapharmacie"),
    ("medecin", "Médecins et soins", _D, "heart", "sante", "medecin|medecins|docteur", "médecin, hôpital, laboratoire, kiné, psychologue"),
    ("dentiste", "Dentiste", _D, "tooth", "sante", "dentiste", "dentiste, orthodontiste"),
    ("optique", "Optique et audition", _D, "glasses", "sante", "opticien|lunettes|optique", "opticien, lunettes, audioprothésiste"),
    ("mutuelle", "Mutuelle", _D, "shield", "sante abonnements", "mutuelle", "cotisation de complémentaire santé"),
    ("beaute", "Coiffeur et beauté", _D, "scissors", "shopping loisirs", "coiffeur|beaute|bien etre", "coiffeur, parfumerie, institut, massage"),
    ("vetements", "Vêtements et accessoires", _D, "shirt", "shopping", "vetements|mode|habits|chaussures", "vêtements, chaussures, bijoux"),
    ("hightech", "High-tech et électroménager", _D, "pc", "shopping", "high tech|high-tech|electronique|informatique", "ordinateur, téléphone, électroménager"),
    ("enligne", "Achats en ligne", _D, "bag", "shopping", "amazon|internet", "site de vente généraliste"),
    ("magasinsport", "Articles de sport", _D, "dumbbell", "shopping loisirs", "", "magasin d'articles de sport"),
    ("bazar", "Bazar et petits prix", _D, "shop", "shopping", "bazar", "magasin à petits prix, déstockage"),
    ("cadeaux", "Cadeaux et fleurs", _D, "gift", "shopping loisirs divers", "cadeaux|cadeau", "fleuriste, cadeau, cagnotte"),
    ("enfants", "Enfants et jouets", _D, "toy", "shopping divers", "enfants|enfant|bebe", "jouets, puériculture"),
    ("animaux", "Animaux", _D, "paw", "shopping divers", "animaux|chien|chat", "vétérinaire, animalerie"),
    ("occasion", "Achats d'occasion", _D, "sync", "shopping", "occasion|vinted", "vente entre particuliers, dépôt-vente"),
    ("frais", "Frais bancaires", _D, "bank", "divers", "frais bancaires|frais|banque", "cotisation de carte, commissions de la banque"),
    ("retrait", "Retraits d'espèces", _D, "cash", "divers", "retraits|retrait|especes|retraits d'especes|retraits especes", "retrait au distributeur de billets"),
    ("cheque", "Chèques", _D, "edit", "divers", "cheques|cheque", "chèque émis"),
    ("proche", "Virements à des proches", _D, "user", "divers", "virements|amis|proches|famille", "argent envoyé à une personne"),
    ("pret", "Crédits", _D, "calc", "divers logement", "credits|credit|prets|emprunts", "crédit à la consommation, leasing"),
    ("don", "Dons et associations", _D, "heart", "divers", "dons|don|associations", "association, don"),
    ("ecole", "Études et formation", _D, "cap", "divers", "etudes|ecole|formation|scolarite", "école, université, auto-école, papeterie"),
    ("garde", "Garde d'enfants", _D, "toy", "divers", "garde|creche|nounou", "crèche, nounou, centre de loisirs"),
    ("poste", "Poste et colis", _D, "mail", "divers shopping", "poste|courrier", "envoi de lettres et de colis"),
    ("service", "Démarches et services", _D, "stamp", "divers", "services|demarches", "mairie, notaire, avocat, pressing, déménagement"),
    ("prevue", "Dépenses planifiées", _D, "cal", "divers", "depense prevue|depenses prevues|depense planifiee", "vacances, cadeau ou achat dont l'argent a été mis de côté d'avance"),
    ("impot", "Impôts", _D, "receipt", "impots divers", "impots|impot", "impôt sur le revenu, taxe foncière"),
    ("amende", "Amendes", _D, "alert", "impots transports divers", "amendes|amende", "amende, forfait post-stationnement"),
    ("salaire", "Salaire", _R, "brief", "revenus", "salaire|salaires|paie|paye", "paie versée par un employeur"),
    ("fraispro", "Remboursements de frais", _R, "receipt", "revenus", "notes de frais|frais professionnels", "note de frais remboursée par l'employeur"),
    ("sante_r", "Remboursements santé", _R, "shield", "revenus", "remboursements sante", "assurance maladie, mutuelle"),
    ("rembours", "Remboursements", _R, "undo", "revenus", "remboursements|remboursement", "achat remboursé, indemnité d'assurance"),
    ("aide", "Aides et allocations", _R, "hand", "revenus", "aides|allocations|caf|chomage", "allocations familiales, chômage, prime"),
    ("retraite", "Retraite et pensions", _R, "clock", "revenus", "retraite|pension", "caisse de retraite"),
    ("bourse", "Bourse d'études", _R, "cap", "revenus", "bourse", "bourse étudiante"),
    ("recu", "Reçu de proches", _R, "user", "revenus", "", "argent reçu d'une personne"),
    ("interets", "Intérêts et dividendes", _R, "trend", "revenus", "interets|dividendes", "intérêts d'un livret, dividendes"),
    ("vente", "Ventes d'occasion", _R, "sync", "revenus", "ventes|vente", "vente entre particuliers"),
    ("loyer_r", "Loyers reçus", _R, "home", "revenus", "loyers|loyers percus|revenus locatifs", "loyer versé par un locataire"),
    ("cashback", "Cashback et parrainage", _R, "coin", "revenus", "cashback|parrainage", "cashback, prime de parrainage"),
    ("depot", "Dépôts d'espèces et de chèques", _R, "inbox", "revenus", "depots", "dépôt d'espèces ou de chèques"),
    ("impot_r", "Impôts remboursés", _R, "receipt", "revenus", "", "remboursement du fisc"),
    ("transfert", "Virements entre mes comptes", _I, "sync", "internes epargne", "virements internes|entre mes comptes", "virement entre ses propres comptes"),
    ("epargne", "Épargne", _I, "target", "epargne internes", "epargne|epargne interne", "versement sur un livret"),
    ("placement", "Bourse et crypto", _I, "trend", "epargne internes", "placements|investissements|investissement|bourse", "versement chez un courtier ou une plateforme crypto"),
)
ITEMS = {k: Item(k, n, kind, icon, tuple(h.split()), frozenset(x for x in a.split("|") if x) | {norm(n)}, hint) for k, n, kind, icon, h, a, hint in _LIST}


FIND = {**{k: " ".join((*sorted(i.names), i.hint)) for k, i in ITEMS.items()}, **{g: " ".join(n) for g, n in GROUPS.items()}}             # ce que l'on peut taper pour trouver une catégorie


# --- lecture des mots -------------------------------------------------------------------------------------------
def flat(text) -> str:
    """Minuscules, sans accent ni ponctuation : « E.LECLERC* » devient « e leclerc ». « PRLVNETFLIX » se sépare."""
    return " ".join(re.sub(r"^prlv(?=[a-z]{3})", "prlv ", x) for x in re.findall(r"[a-z0-9]+", norm(text)))


def _index(*tables: tuple) -> tuple[dict, dict, int]:
    """Tables de mots → {phrase: (poids, clé)}, à l'identique et par début de mot."""
    whole, start, most = {}, {}, 1
    for table, base in tables:
        for key, text in table.items():
            for w in text.split(","):
                w = " ".join(w.split())
                weight = {"!": 3, "~": 1, "?": 0}.get(w[:1], base)
                w = w.lstrip("!~?").replace("-", " ")
                box, w = (start, w[:-1]) if w.endswith("*") else (whole, w)
                if w and (w not in box or box[w][0] < weight):
                    box[w] = (weight, key)
                    most = max(most, w.count(" ") + 1)
    return whole, start, most


_ALL, _ACTS, _PAID = _index((SHOPS, 2), (WORDS, 1)), _index((WORDS, 1)), _index((PAYERS, 2))


def look(text: str, index: tuple = _ALL) -> Optional[str]:
    """La catégorie que désignent les mots du texte : le mot le plus sûr, puis la plus longue expression, puis la première."""
    whole, start, most = index
    t, best = text.split(), None
    for i in range(len(t)):
        for n in range(min(most, len(t) - i), 0, -1):
            head, last = " ".join(t[i:i + n - 1]), t[i + n - 1]
            head = head + " " if head else ""
            hit = whole.get(head + last) or next((start[head + last[:k]] for k in range(len(last), 2, -1) if head + last[:k] in start), None)
            if hit and (best is None or (hit[0], n, -i) > best[0]):
                best = ((hit[0], n, -i), hit[1])
    return best[1] if best else None


# --- lecture du libellé -----------------------------------------------------------------------------------------
_WAYS = tuple((w, re.compile(rf"(?:{rx})\b")) for w, rx in (
    ("retour", r"remb(?:ours\w*|t)?|avoir|annulation|credit carte|refund|reversal|erstattung|ruckerstattung|devolucion|rimborso|storno|reembolso|estorno|terugbetaling"),
    ("retrait", r"retraits?|ret dab|dab|gab|cash withdrawal|atm|withdrawal|bargeld\w*|geldautomat\w*|retirada|cajero|prelievo|bancomat|levantamento|geldopname|geldautomaat"),
    ("cheque", r"cheques?|chq|scheck|assegno"),
    ("debit", r"prlv|prelevement\w*|prelevt|prel|direct debit|dd|lastschrift|sepa lastschrift|basislastschrift|recibo|adeudo|domiciliacion|addebito|incasso|debito direto"),
    ("vir", r"vir|virement\w*|vrt|virt|transfer|faster payment|bank transfer|standing order|ueberweisung|uberweisung|dauerauftrag|transferencia|bizum|bonifico|overboeking|wero|paylib|lydia"),
    ("carte", r"facture carte|paiement|achat|carte|cb|card|kartenzahlung|visa|compra|pagamento|betaalautomaat|pos"),
))
_OWN = re.compile(r"\b(?:cpte a cpte|cpt a cpt|compte a compte|vir(?:ement)? interne|virements? internes?|entre (?:mes |vos |ses )?comptes|internal transfer|between accounts|own account|umbuchung|eigenubertrag|"
                  r"traspaso|giroconto|transferencia interna|transferencia entre contas|eigen rekening)\b")
_SAVE = re.compile(r"\b(?:livret\w*|ldds?|lep|pel|cel|csl|epargne|savings?|sparkonto|tagesgeld\w*|ahorros?|risparmio|conto deposito|poupanca|spaar\w*)\b")
_BOOK = re.compile(r"\b(?:livret\w*|ldds?|epargne|savings?|sparkonto|tagesgeld\w*|ahorros?|risparmio|poupanca|spaarrekening)\b")      # les mêmes, sans les sigles qui sont aussi des noms de famille
_FEE = re.compile(r"(?:commissions?|comm? intervention|frais|agios|f cotis\w*|cotis\w* (?:a une offre|offre|trimestrielle|mensuelle|annuelle|carte|cb|visa|mastercard|gold|premier|compte|bancaire|esprit|globe|jazz|"
                  r"eurocompte|formule|service|pack|convention)|fact sgt\w*|tenue de compte|interets? debiteurs?|abonnement (?:sms|offre|banque)|account fee|monthly fee|fees?|bank charges?|overdraft|kontofuhrung\w*|entgelt\w*|"
                  r"gebuhr\w*|comision\w*|commission[ei]|canone|comissao|manutencao de conta|bankkosten)\b")
_INTEREST = re.compile(r"(?:\w+ ){0,2}(?:interets?|int crediteurs|interest|zinsen|habenzinsen|intereses|interessi|juros|rente|dividend\w*|coupons?|dividendos?|cedola)\b")
_DEPOSIT = re.compile(r"(?:versements? (?:d )?especes|vers especes|depot (?:d )?especes|depot (?:de )?cheques?|remise (?:de )?(?:cheques?|chq|especes)|rem chq|cash deposit|einzahlung|ingreso efectivo|versamento contanti|storting)\b")
_SALARY = re.compile(r"\b(?:salaires?|paie|paye|remunerations?|traitement|solde de tout compte|payroll|salary|wages?|gehalt|lohn|bezuge|nominas?|stipendio|salario|ordenado|vencimento|loon|salaris)\b")
_EXPENSE = re.compile(r"\b(?:notes? de frais|remb\w* (?:de |des )?frais|frais (?:de )?(?:deplacements?|mission|pro|professionnels?|km|kilometriques?|repas)|ndf|expenses?|spesen\w*|reisekosten|gastos de viaje|rimborso spese|"
                      r"ajudas de custo|onkosten\w*)\b")
_FRIEND = re.compile(r"\b(?:wero|paylib|bizum|lydia|swish|envoi d argent)\b")             # paiement entre particuliers
_CIVIL = {"m", "mr", "mme", "mlle", "mle", "melle", "monsieur", "madame", "mademoiselle", "mrs", "ms", "herr", "frau", "sr", "sra", "sig", "dhr", "mevr"}
_FIRM = set("""sas sasu sarl eurl sa sci scp selarl gie snc ltd limited inc llc plc gmbh ag kg ug bv nv srl spa sl slu lda association asso mairie commune tresor banque bank credit caisse mutuelle assurance assurances societe ste ets
    etablissements groupe group holding services service syndicat syndic agence cabinet office centre ecole universite college lycee club comite federation union cooperative scop fondation hopital clinique entreprise company""".split())
_TRADES = set("boucher boulanger marchand poissonnier patissier couturier tailleur meunier fromager epicier marche pain caviste couvreur cave caves ferme brasseur vin chateau bijou metzger backer".split())      # des métiers, mais aussi des noms de famille
_COMMON = set("""pour avec les des une aux famille saint sainte nouvel nouvelle mois annee copain copine ami amie amis the and for with family new month year friend para con los las del familia mes nuevo ano amigo amiga fur und mit der die das
    familie neu monat jahr freund freundin per con gli una nuovo mese anno amico amica com dos das uma novo ano voor met het een nieuw maand jaar vriend vriendin janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre
    january february march april may june july august september october november december""".split())
_NOISE = set("""vir virement virements vrt virt sepa inst instantane instantanes permanent emis recu recus europeen vers pour de du des la le web en votre faveur tiers to from an von para a da van naar bank transfer faster payment standing order
    ou et und and y e ref motif compte comptes cpte cpt interne internes entre mes vos ses wero paylib bizum lydia envoi d argent notprovided non communique bonifico uberweisung transferencia overboeking""".split())


def way_of(text: str) -> Optional[str]:
    """Ce qu'est l'opération, d'après le début du libellé : paiement, virement, prélèvement, retrait, chèque ou remboursement."""
    return next((w for w, rx in _WAYS if rx.match(text)), None)


def people(who: str) -> bool:
    """Une personne, et non une entreprise : une civilité, ou un prénom connu à côté d'un nom (« GARAGE MARTIN » reste un garage)."""
    t = who.split()
    if _FIRM & set(t):
        return False
    rest = [x for x in t if x not in _NOISE and x not in _CIVIL and x.isalpha()]
    if rest and _CIVIL & set(t):
        return True
    return 2 <= len(rest) <= 5 and any(x in PRENOMS for x in rest) and look(" ".join(x for x in rest if x not in PRENOMS and x not in _TRADES), _ACTS) is None


def own_name(text) -> frozenset:
    """Nom et prénom d'un titulaire, sans l'ordre ni la civilité. Vide s'il n'y a pas les deux : un prénom seul désigne trop de monde."""
    t = frozenset(x for x in flat(text).split() if x not in _NOISE and x not in _CIVIL and x.isalpha() and len(x) > 1)
    return t if 2 <= len(t) <= 5 and not t & _FIRM else frozenset()


def topics(names: Iterable[str]) -> set:
    """Les mots qui désignent une dépense planifiée : « Ski en famille (20 au 27 février) » donne « ski »."""
    return {w for n in names for w in flat(n).split() if len(w) > 2 and w.isalpha() and w not in _COMMON}


def owners(labels: Iterable[str]) -> set:
    """Les titulaires que la banque nomme elle-même dans ses virements de compte à compte."""
    return {n for n in (own_name(party(x)[0]) for x in labels if _OWN.search(flat(x))) if n}


def guess(label: str, amount: float, own: Iterable[frozenset] = (), paid: bool = False, planned: set = frozenset()) -> Optional[str]:
    """Clé du catalogue pour cette opération, ou None si rien n'est assez sûr. `own` : noms des titulaires ; `paid` : ce montant est
    le net d'une fiche de paye ; `planned` : mots des dépenses planifiées. Un achat remboursé revient dans la catégorie du commerçant,
    dont il diminue les dépenses."""
    s = flat(label)
    way, neg = way_of(s), amount < 0
    who, why = map(flat, party(label)) if way == "vir" else ("", "")
    if paid and not neg:
        return "salaire"
    broker = look(s, _PAID if not neg else _ALL) == "placement" or neg and way == "vir" and "finary" in who.split()       # l'abonnement se paie par carte
    if _OWN.search(s) or way == "vir" and any(n <= set(who.split()) for n in own):
        return "placement" if broker else "epargne" if _SAVE.search(s) else "transfert"
    if neg:
        if way == "retrait" or re.search(r"\bretrait (?:dab|gab|especes|au distributeur)\b", s):
            return "retrait"
        if way is None and _FEE.match(s):
            return "frais"
        if way == "cheque":
            return "cheque"
        if way == "vir":
            if broker:
                return "placement"
            if planned & set(why.split()):                             # payée avec l'argent déjà mis de côté : le budget du mois n'y est pour rien
                return "prevue"
            if people(who) or _FRIEND.search(s):
                return look(why, _ACTS) or ("epargne" if _BOOK.search(s) else "proche")      # « resto », « loyer » : le motif dit mieux que le nom
            return "epargne" if _SAVE.search(s) else look(f"{who} {why}")
        k = look(s)
        return "energie" if way == "debit" and k == "carburant" else k            # un prélèvement de TotalEnergies : le contrat, pas la pompe
    if _DEPOSIT.match(s):
        return "depot"
    if way is None and _INTEREST.match(s):
        return "interets"
    if way in ("retour", "carte"):
        return (look(s, _PAID) if way == "retour" else None) or look(s) or "rembours"
    if _SALARY.search(s):
        return "salaire"
    k = look(s, _PAID)
    if k:
        return k
    if _EXPENSE.search(s):
        return "fraispro"
    if way == "vir":
        if people(who) or _FRIEND.search(s):
            return "epargne" if _BOOK.search(s) else "recu"
        return "epargne" if _SAVE.search(s) else "rembours" if look(who) else None
    return look(s)


# --- place dans la liste de l'utilisateur ------------------------------------------------------------------------
def find(cats: list[dict], key: str) -> Optional[dict]:
    """La catégorie de l'utilisateur qui est déjà celle-ci, d'après sa clé, sinon son nom."""
    it = ITEMS[key]
    return next((c for c in cats if c.get("key") == key), None) or next((c for c in cats if not c.get("key") and c["kind"] == it.kind and norm(c["name"]) in it.names), None)


def tag(cats: list[dict]) -> list[dict]:
    """Retient ce que désigne chaque catégorie de l'utilisateur d'après son nom : il pourra la renommer sans que rien ne se perde."""
    for c in cats:
        if c.get("parent"):
            continue
        n = norm(c["name"])
        g = next((g for g, names in GROUPS.items() if n in names), None)
        k = next((i.key for i in ITEMS.values() if n in i.names and i.kind == c["kind"]), None)
        if g and "group" not in c and not any(x.get("group") == g for x in cats):
            c["group"] = g
        if k and "key" not in c and not any(x.get("key") == k for x in cats):
            c["key"] = k
    return cats


def area(cats: list[dict], group: str) -> Optional[dict]:
    """La catégorie principale de l'utilisateur pour ce groupe : « Plaisir » pour les restaurants, s'il n'a rien de plus précis."""
    return next((c for c in cats if c.get("group") == group and not c.get("parent")), None) or next((c for k, i in ITEMS.items() if i.homes[0] == group and (c := home(cats, k))), None)


def home(cats: list[dict], key: str) -> Optional[dict]:
    """Le groupe de l'utilisateur où ranger cette catégorie."""
    it, tops = ITEMS[key], [c for c in cats if not c.get("parent")]
    for g in it.homes:
        c = next((c for c in tops if c.get("group") == g), None) or next((c for c in tops if c["kind"] == it.kind and norm(c["name"]) in GROUPS[g]), None)
        if c and c["kind"] == it.kind:
            return c
    return None
