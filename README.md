# Communiktor for Odoo

Send your invoices on WhatsApp with their PDF, remind the customers who are late, and get paid with mobile money links. Works on Odoo 18, 19 and 20, Community and Enterprise.

- **A WhatsApp button** on invoices, quotations, orders and contacts. The message is ready, you can change it before it leaves.
- **Automatic messages** when an invoice is confirmed or paid, when a quotation is sent, when an order is confirmed. Each one is off until you turn it on.
- **Reminders of late invoices**, 1, 7 and 15 days after the due date, or the days you choose. They stop when the invoice is paid.
- **Payment links**: the customer pays with mobile money, straight to your own account, and the payment is registered on the invoice (invoices in CFA francs of Central Africa, XAF).
- Works with a number of the WhatsApp app and with the official WhatsApp API and its templates.
- Every message is kept in the discussion of the document.

| Folder | For |
| --- | --- |
| `communiktor` | Invoices, reminders, payments, contacts |
| `communiktor_sale` | Quotations and orders. Installs by itself when the Sales app is there |

## Install

1. Put both folders in the addons path of your Odoo (on Odoo.sh, in your repository). Odoo Online does not take modules from outside.
2. Restart Odoo, turn on the developer mode, then *Apps > Update Apps List*.
3. Install **Communiktor**, and open *Communiktor > Settings*.
4. Paste an API key from your [Communiktor dashboard](https://communiktor.com/api-keys), click *Connect*, and choose the number the messages leave from.
5. Turn on the messages you want in *Communiktor > Automatic messages*.

Odoo may run on a computer of your office: the PDF goes to Communiktor, no address has to be reachable from the internet. Payments are then found by the regular check instead of at once.

## Guide

<https://docs.communiktor.com/docs/integrations/odoo>

## What leaves your Odoo

The phone number, the text and the PDF of the messages you send, and the amount and number of the invoices with a payment link. They go to `api.communiktor.com`, with your API key. See the [privacy policy](https://communiktor.com/privacy-policy).

## Development

```sh
odoo -d test -i communiktor_sale --test-enable --test-tags /communiktor,/communiktor_sale --stop-after-init
python3 words.py   # writes the French files, stops when a text has no translation
```

Odoo 20 keeps the access rights in one new model: `security/access.xml` loads the files the installed version knows.

## License

LGPL-3
