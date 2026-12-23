#!/usr/bin/env python3
"""Writes the French files of the Odoo modules, and stops when a text has no translation.

The .pot files come from Odoo itself:
    odoo -d <database> --modules=communiktor --i18n-export=communiktor.pot
then: python3 integrations/odoo/words.py
"""
import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
FRENCH = {
    '%(team)s, credit: %(credit)s FCFA': '%(team)s, crédit : %(credit)s FCFA',
    '(payment link)': '(lien de paiement)',
    '<br/>A line about something the document does not have, such as a payment link, is left out.': "<br/>Une ligne qui parle de ce que le document n'a pas, comme un lien de paiement, est retirée.",
    'Connected:': 'Connecté :',
    '<span class="o_stat_text">WhatsApp</span>': '<span class="o_stat_text">WhatsApp</span>',
    'A text only reaches a customer who wrote to you in the last 24 hours.': "Un texte n'arrive qu'au client qui vous a écrit dans les dernières 24 heures.",
    'API address': "Adresse de l'API",
    'API key': 'Clé API',
    'Amount': 'Montant',
    'Asked by a visitor': 'Demandé par un visiteur',
    'Attach the PDF': 'Joindre le PDF',
    'Automatic WhatsApp message': 'Message WhatsApp automatique',
    'Automatic messages': 'Messages automatiques',
    'Body': 'Texte',
    'Cancel': 'Annuler',
    'Canceled': 'Annulé',
    'Checks': 'Vérifications',
    'Choose what leaves by itself, and write your texts.': 'Choisissez ce qui part tout seul, et écrivez vos textes.',
    'Code': 'Code',
    'Communiktor': 'Communiktor',
    'Communiktor API': 'API Communiktor',
    'Communiktor API address': "Adresse de l'API Communiktor",
    'Communiktor API key': 'Clé API Communiktor',
    'Communiktor Hook': 'Webhook Communiktor',
    'Communiktor Hook Secret': 'Secret du webhook Communiktor',
    'Communiktor Link': 'Liens Communiktor',
    'Communiktor Reminded On': 'Dernières relances Communiktor',
    'Communiktor account': 'Compte Communiktor',
    'Communiktor did not answer. Try again in a moment.': "Communiktor n'a pas répondu. Réessayez dans un instant.",
    'Communiktor error': 'Erreur Communiktor',
    'Communiktor: WhatsApp messages and payment links': 'Communiktor : messages WhatsApp et liens de paiement',
    'Communiktor is an online service. Once connected, what you send goes to it: the phone number, the text and the PDF of the messages, the name of the document or of the contact, and the number and amount of the invoices with a payment link.':
        "Communiktor est un service en ligne. Une fois connecté, ce que vous envoyez lui parvient : le numéro de téléphone, le texte et le PDF des messages, le nom du document ou du contact, ainsi que le numéro et le montant des factures avec un lien de paiement.",
    'Companies': 'Sociétés',
    'Company': 'Société',
    'Company currency name': 'Devise de la société',
    'Config Settings': 'Paramètres de configuration',
    'Connect': 'Connecter',
    'Connect your Communiktor account and choose a number first, in Settings, Communiktor.': "Connectez d'abord votre compte Communiktor et choisissez un numéro, dans Paramètres, Communiktor.",
    'Connect your Communiktor account and choose a number first.': "Connectez d'abord votre compte Communiktor et choisissez un numéro.",
    'Contact': 'Contact',
    'Create an API key in your Communiktor dashboard, paste it here, then connect.': 'Créez une clé API dans votre console Communiktor, collez-la ici, puis connectez.',
    'Created by': 'Créé par',
    'Created on': 'Créé le',
    'Currency': 'Devise',
    'Currency Code (ISO 4217)': 'Code de la devise (ISO 4217)',
    'Customer': 'Client',
    'Data': 'Données',
    'Date': 'Date',
    'Days after the due date': "Jours après l'échéance",
    'Display Name': "Nom d'affichage",
    'Document': 'Document',
    'Document id': 'Identifiant du document',
    'Document model': 'Modèle du document',
    'Document sent on WhatsApp': 'Document envoyé sur WhatsApp',
    'Event': 'Événement',
    'Expires At': 'Expire le',
    'Fill in your WhatsApp number with its country code first.': "Indiquez d'abord votre numéro WhatsApp avec son indicatif.",
    'First bank journal': 'Premier journal de banque',
    'Has Link': 'Avec lien',
    'Has Pdf': 'Avec PDF',
    'Hello {customer}, here is your invoice {number} of {total}, to pay by {due_date}.\nPay with mobile money: {payment_link}\nThank you! {company}':
        'Bonjour {customer}, voici votre facture {number} de {total}, à régler avant le {due_date}.\nPayer par mobile money : {payment_link}\nMerci de votre confiance. {company}',
    'Hello {customer}, unless we are mistaken, invoice {number} was due on {due_date} and {due} is still to pay.\nPay with mobile money: {payment_link}\nIf it is already done, please ignore this message. {company}':
        "Bonjour {customer}, sauf erreur de notre part, la facture {number} est échue depuis le {due_date} et il reste {due} à régler.\nPayer par mobile money : {payment_link}\nSi c'est déjà fait, ne tenez pas compte de ce message. {company}",
    'Hello {customer}, we received your payment of invoice {number}. Thank you! {company}':
        'Bonjour {customer}, nous avons bien reçu votre règlement de la facture {number}. Merci ! {company}',
    'ID': 'ID',
    'Identifier': 'Identifiant',
    'Instance': 'Numéro utilisé',
    'Invoice': 'Facture',
    'Invoice paid': 'Facture payée',
    'Invoices that were late before this date get no reminder.': "Les factures en retard avant cette date n'ont pas de relance.",
    'Journal': 'Journal',
    'Journal Entry': 'Pièce comptable',
    'Journal of the mobile money payments': 'Journal des paiements mobile money',
    'Key': 'Clé',
    'Kind': 'Type',
    'Label': 'Libellé',
    'Language': 'Langue',
    'Last Updated by': 'Mis à jour par',
    'Last Updated on': 'Mis à jour le',
    'Late invoice': 'Facture en retard',
    'Leave it empty, unless Communiktor gave you another one.': 'Laissez vide, sauf si Communiktor vous en a donné une autre.',
    'Line': 'Ligne',
    'Link': 'Lien',
    'Message': 'Message',
    'Messages': 'Messages',
    'Messages and payments': 'Messages et paiements',
    'Messages leave from': 'Les messages partent de',
    'Mobile money payment link': 'Lien de paiement mobile money',
    'Mobile money payment links': 'Liens de paiement mobile money',
    'My own text': 'Mon propre texte',
    'Name': 'Nom',
    'New invoice': 'Nouvelle facture',
    'Next Check': 'Prochaine vérification',
    'No Communiktor API key': 'Pas de clé API Communiktor',
    'No automatic WhatsApp message': 'Pas de message WhatsApp automatique',
    'No message yet': "Aucun message pour l'instant",
    'No payment link yet': "Aucun lien de paiement pour l'instant",
    'No valid phone number for this customer.': 'Pas de numéro de téléphone valable pour ce client.',
    'Not sent': 'Non envoyé',
    'Not sent on %(date)s: %(reason)s': 'Non envoyé le %(date)s : %(reason)s',
    'Not sent: %s': 'Non envoyé : %s',
    'Note': 'Note',
    'Number': 'Numéro',
    'Odoo could not make the PDF.': "Odoo n'a pas pu créer le PDF.",
    'Official': 'Officiel',
    'Official WhatsApp API': 'API WhatsApp officielle',
    'On the official WhatsApp API, a text only reaches a customer who wrote to you in the last 24 hours. For the others, add a template to the automatic message.':
        "Avec l'API WhatsApp officielle, un texte n'arrive qu'au client qui vous a écrit dans les dernières 24 heures. Pour les autres, ajoutez un modèle au message automatique.",
    'Open the dashboard': 'Ouvrir la console',
    'Paid At': 'Payé le',
    'Paid with the payment link %s': 'Payée avec le lien de paiement %s',
    'Paid, but Odoo could not register the payment': "Payé, mais Odoo n'a pas pu enregistrer le paiement",
    'Paid more than what was left to pay': "Payé plus que ce qu'il restait à régler",
    'Paid, but the invoice is no longer confirmed': "Payé, mais la facture n'est plus confirmée",
    'Paid, but the invoice was already paid': 'Payé, mais la facture était déjà payée',
    'Partner': 'Partenaire',
    'Payment': 'Paiement',
    'Payment links': 'Liens de paiement',
    'Payment links are for invoices in CFA francs (XAF).': 'Les liens de paiement sont pour les factures en francs CFA (XAF).',
    'Payment links are for invoices in CFA francs of Central Africa (XAF).': "Les liens de paiement sont pour les factures en francs CFA d'Afrique centrale (XAF).",
    'Payment links go from 100 to 5,000,000 FCFA.': 'Les liens de paiement vont de 100 à 5 000 000 FCFA.',
    'Phone': 'Téléphone',
    'Reason': 'Raison',
    'Refresh': 'Actualiser',
    'Required': 'Obligatoire',
    'Res': 'Document',
    'Res Model': 'Modèle du document',
    'Rule': 'Message automatique',
    'Send': 'Envoyer',
    'Send a test message': 'Envoyer un message de test',
    'Send on WhatsApp': 'Envoyer sur WhatsApp',
    'Sending': 'En cours',
    'Sends WhatsApp messages by hand, from an invoice, an order or a contact. The invoicing and sales users have it.':
        "Envoie des messages WhatsApp à la main, depuis une facture, une commande ou un contact. Les utilisateurs de la facturation et des ventes l'ont.",
    'Sent': 'Envoyé',
    'Sent On': 'Envoyé le',
    'Sent automatically': 'Envoi automatique',
    'Sent on %(date)s to %(phone)s': 'Envoyé le %(date)s au %(phone)s',
    'Sent. Check your WhatsApp.': 'Envoyé. Regardez votre WhatsApp.',
    'Sequence': 'Séquence',
    'Settings': 'Paramètres',
    'Since': 'Depuis',
    'State': 'État',
    'Template': 'Modèle',
    'Template of an automatic WhatsApp message': "Modèle d'un message WhatsApp automatique",
    'Templates': 'Modèles',
    'Templates of the official WhatsApp API': "Modèles de l'API WhatsApp officielle",
    'Test from %s: your WhatsApp messages work.': 'Test de %s : vos messages WhatsApp fonctionnent.',
    'The API address must start with https://.': "L'adresse de l'API doit commencer par https://.",
    'The file was refused (HTTP %s).': 'Le fichier a été refusé (HTTP %s).',
    'The first message to a customer is a template approved by Meta. Add one per language: the customer gets the one in their language, or the first one.':
        'Le premier message à un client est un modèle approuvé par Meta. Ajoutez-en un par langue : le client reçoit celui de sa langue, ou le premier.',
    'The message is empty.': 'Le message est vide.',
    'The message leaves in a moment': 'Le message part dans un instant',
    'The messages of Communiktor do not leave by themselves for this customer.': 'Les messages de Communiktor ne partent pas tout seuls pour ce client.',
    'The numbers of your Communiktor account. Refresh to see a new one.': 'Les numéros de votre compte Communiktor. Actualisez pour en voir un nouveau.',
    'The payment link %(code)s (%(amount)s FCFA) was paid, but this invoice was already paid.': 'Le lien de paiement %(code)s (%(amount)s FCFA) a été payé, mais cette facture était déjà payée.',
    'The payment link %(code)s (%(amount)s FCFA) was paid, but this invoice is no longer confirmed: the payment is not registered.':
        "Le lien de paiement %(code)s (%(amount)s FCFA) a été payé, mais cette facture n'est plus confirmée : le paiement n'est pas enregistré.",
    'The payment link %(code)s received %(paid)s FCFA, but only %(amount)s FCFA was left to pay: the rest is not registered.':
        "Le lien de paiement %(code)s a reçu %(paid)s FCFA, mais il ne restait que %(amount)s FCFA à régler : le surplus n'est pas enregistré.",
    'The payment link %s was paid, but Odoo could not register the payment.': "Le lien de paiement %s a été payé, mais Odoo n'a pas pu enregistrer le paiement.",
    'The sending was cut: check in WhatsApp whether the message left.': "L'envoi a été coupé : regardez dans WhatsApp si le message est parti.",
    'The template': 'Le modèle',
    'The word {payment_link} in a message becomes a link the customer pays with mobile money.': 'Le mot {payment_link} dans un message devient un lien que le client paie par mobile money.',
    'The word {payment_link} is a link the customer pays with mobile money, straight to your own account, connected once in Communiktor. The payment is then registered on the invoice.':
        'Le mot {payment_link} est un lien que le client paie par mobile money, directement sur votre propre compte, connecté une fois dans Communiktor. Le paiement est ensuite enregistré sur la facture.',
    'This document cannot be paid with a link.': 'Ce document ne peut pas être payé par lien.',
    'This document does not exist any more.': "Ce document n'existe plus.",
    'This phone number is not valid. Write it with its country code.': "Ce numéro de téléphone n'est pas valable. Écrivez-le avec son indicatif.",
    'This template belongs to another WhatsApp number.': "Ce modèle est celui d'un autre numéro WhatsApp.",
    'To': 'À',
    'To try it: you get the message.': 'Pour essayer : vous recevez le message.',
    'Too many messages in an hour, asked by visitors of the shop.': "Trop de messages en une heure, demandés par des visiteurs de la boutique.",
    'Too many messages to this number today, asked by visitors of the shop.': "Trop de messages à ce numéro aujourd'hui, demandés par des visiteurs de la boutique.",
    'Turn on an automatic message, or use the WhatsApp button of an invoice.': "Activez un message automatique, ou utilisez le bouton WhatsApp d'une facture.",
    'Value': 'Valeur',
    'Value of a WhatsApp template': "Valeur d'un modèle WhatsApp",
    'Values': 'Valeurs',
    'Waiting': 'En attente',
    'WhatsApp': 'WhatsApp',
    'WhatsApp app': 'Application WhatsApp',
    'WhatsApp message': 'Message WhatsApp',
    'WhatsApp message not sent to %(phone)s: %(reason)s': 'Message WhatsApp non envoyé au %(phone)s : %(reason)s',
    'WhatsApp message sent to %s': 'Message WhatsApp envoyé au %s',
    'WhatsApp number': 'Numéro WhatsApp',
    'WhatsApp template approved by Meta': 'Modèle WhatsApp approuvé par Meta',
    'Words': 'Mots',
    'Words you can use:': 'Mots utilisables :',
    'Privacy policy': 'Politique de confidentialité',
    'Your WhatsApp number': 'Votre numéro WhatsApp',
    'Your message': 'Votre message',
    'https://api.communiktor.com': 'https://api.communiktor.com',
    'dear customer': 'cher client',
    '{payment_link} becomes a mobile money payment link.': '{payment_link} devient un lien de paiement mobile money.',
    '{pdf}': '{pdf}',
    'Hello {customer}, here is our quotation {number} of {total}.\nIt is valid until {valid_until}.\nAny question? Reply here. {company}':
        "Bonjour {customer}, voici notre devis {number} de {total}.\nIl est valable jusqu'au {valid_until}.\nUne question ? Répondez ici. {company}",
    'Hello {customer}, your order {number} of {total} is confirmed. {company}': 'Bonjour {customer}, votre commande {number} de {total} est bien enregistrée. {company}',
    'Order confirmed': 'Commande confirmée',
    'Quotation sent': 'Devis envoyé',
    'Sales Order': 'Bon de commande',
}


def quoted(text):
    lines = [line.replace('\\', '\\\\').replace('"', '\\"') for line in text.split('\n')]
    if len(lines) == 1:
        return '"%s"' % lines[0]
    return '""\n' + '\n'.join('"%s%s"' % (line, '\\n' if i < len(lines) - 1 else '') for i, line in enumerate(lines))


missing = []
for module in ('communiktor', 'communiktor_sale'):
    folder = HERE / module / 'i18n'
    blocks = (folder / f'{module}.pot').read_text().strip().split('\n\n')
    out = ['''# Translation of Odoo Server.
# This file contains the translation of the following modules:
# \t* %s
#
msgid ""
msgstr ""
"Language: fr\\n"
"MIME-Version: 1.0\\n"
"Content-Type: text/plain; charset=UTF-8\\n"
"Content-Transfer-Encoding: 8bit\\n"
"Plural-Forms: nplurals=2; plural=(n > 1);\\n"''' % module]
    for block in blocks[1:]:
        source = re.search(r'^msgid ((?:".*"\n?)+)', block, re.MULTILINE)
        text = ''.join(ast.literal_eval(line) for line in source[1].strip().split('\n'))
        if text not in FRENCH:
            missing.append(text)
            continue
        out.append(block[:source.start()] + 'msgid ' + quoted(text) + '\nmsgstr ' + quoted(FRENCH[text]))
    (folder / 'fr.po').write_text('\n\n'.join(out) + '\n')
if missing:
    sys.exit('No French for:\n' + '\n'.join(repr(text) for text in missing))
