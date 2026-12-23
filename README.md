# Communiktor for Odoo

Send your invoices on WhatsApp with their PDF, remind the customers who are late, and get paid with mobile money links. Works on Odoo 18, 19 and 20, Community and Enterprise.

- **A WhatsApp button** on invoices, quotations, orders and contacts. The message is ready, you can change it before it leaves.
- **Automatic messages** when an invoice is confirmed or paid, when a quotation is sent, when an order is confirmed. Each one is off until you turn it on.
- **Reminders of late invoices**, 1, 7 and 15 days after the due date, or the days you choose. They stop when the invoice is paid.
- **Payment links**: the customer pays with mobile money, straight to your own account, and the payment is registered on the invoice (invoices in CFA francs of Central Africa, XAF).
- Works with a number of the WhatsApp app and with the official WhatsApp API and its templates.
- Every message is kept in the discussion of the document.

| Folder | Name in Odoo | For |
| --- | --- | --- |
| `communiktor` | Invoices on WhatsApp | Invoices, reminders, payments, contacts |
| `communiktor_sale` | Quotations on WhatsApp | Quotations and orders. Installs by itself when the Sales app is there |

## Install

1. Put both folders in the addons path of your Odoo (on Odoo.sh, in your repository). Odoo Online does not take modules from outside.
2. Restart Odoo, turn on the developer mode, then *Apps > Update Apps List*.
3. Search for `communiktor`, install **Invoices on WhatsApp**, and open *Communiktor > Settings*.
4. Paste an API key from your [Communiktor dashboard](https://communiktor.com/api-keys), click *Connect*, and choose the number the messages leave from.
5. Turn on the messages you want in *Communiktor > Automatic messages*.

Odoo may run on a computer of your office: the PDF goes to Communiktor, no address has to be reachable from the internet. Payments are then found by the regular check instead of at once.

## Who can send

The WhatsApp button is for the users of the *Send on WhatsApp* group. The invoicing and sales users have it from the installation, and you can give it to others on their user form. To take it away, remove it from the groups that *Invoicing* or *Sales* includes, then from the users who still have it. Payment links are for the invoicing users and the administrators.

With an online shop, anyone can type any number. The orders of your customers send their message, but a number gets 5 of them a day and the company sends 60 an hour at most, and a name that contains a link becomes "dear customer".

## Guide

<https://docs.communiktor.com/docs/integrations/odoo>

## What leaves your Odoo

The phone number, the text and the PDF of the messages you send, the name of the document or of the contact, and the amount and number of the invoices with a payment link. They go to `api.communiktor.com`, with your API key, and nothing leaves before you connect. When you use payment links, the address of your Odoo goes too, to tell it about the payments. See the [privacy policy](https://communiktor.com/privacy-policy).

## Remove it

Uninstalling the module deletes its data, API key included. Delete the key in your [Communiktor dashboard](https://communiktor.com/api-keys) too: it is then worth nothing, wherever a copy of the database is.

## Development

```sh
odoo -d test -i communiktor_sale --test-enable --test-tags /communiktor,/communiktor_sale --stop-after-init
python3 words.py   # writes the French files, stops when a text has no translation
```

Odoo 19 sorts the groups by privilege, and Odoo 20 keeps the access rights in one new model: `security/access.xml` loads the files the installed version knows. The API address is in https, except for a test API on `localhost`.

## License

LGPL-3
