# BreadFlow: A Quick Guide for Bhargav and Ketki

This is a plain guide to running BreadFlow day to day. It does not cover setting
the system up on a server, that is in DEPLOYMENT.md for your developer.

## Logging in

Go to the BreadFlow login page and select the "Owner" tab, then enter your email
and password. You will be signed out automatically after 8 hours of inactivity,
so you may need to log in again if you have not used it for a while.

## Adding a new client

1. From the sidebar, go to Clients.
2. Click to add a new client.
3. Fill in their business name, ABN, delivery zone, their two fixed delivery
   days, and the delivery charge.
4. Tick the products this client is allowed to order, and set the price and pack
   size you have agreed with them for each one.
5. Set a temporary password for them. BreadFlow emails them their login details
   automatically. If that email ever fails to send, you will see a message
   telling you to pass the login details on yourself.

A client only ever sees the products you have ticked for them, at the price you
set for them, never the full product list or other clients' prices.

## Editing a client's catalogue and delivery days

From the Clients list, open a client and choose to edit their products. Here you
can tick or untick products, and change their agreed price. Pack sizes carry over
from what is already agreed, or from the product's normal pack size for a newly
added product.

To change a client's delivery days or delivery charge, this is also done from
their client record.

If a client should no longer be able to log in or order, deactivate them from the
Clients list instead of deleting them, so their order and invoice history is kept.
You can reactivate them later the same way.

## Approving or rejecting orders

New orders start as pending. From the sidebar, Orders shows you a badge with how
many are waiting. Open the pending orders list to approve or reject each one.

If you reject an order, you can add a short reason. The client is emailed
automatically either way, and a rejection includes your reason if you gave one.

The main Orders page lets you search, filter by status or date, and sort through
every order ever placed, not just the pending ones, with a "View Pending Orders"
button to jump straight back to the queue that needs your attention.

## Production lists

From the sidebar, go to Production. Pick a date (it defaults to today) and
BreadFlow totals up everything approved for that day, with a small buffer added
automatically. The list shows totals per product only, never client names, since
it is meant to be printed and handed to the bakers.

## Invoices

From the sidebar, go to Invoices to generate invoices for a billing period across
every client with approved orders in that range. Each invoice separates GST-free
bakery items from anything taxable, and adds delivery charges and GST on top.

From the same page you can:

- Download an invoice as a PDF.
- Email a single invoice, or email every draft invoice at once.
- Mark an invoice as paid once you have been paid for it.

An invoice only changes from draft to sent once it has actually been emailed
successfully.

## Drivers and deliveries

When you approve an order, BreadFlow automatically puts it on your driver's
docket, there is nothing extra you need to click. The driver logs in on their
own phone or device, sees today's docket (which client, which products, any
special delivery instructions), and marks each delivery as done by uploading a
photo as proof.

This assumes Bread Staple has one active driver account set up. If you ever see
a message saying an order was approved but no driver could be assigned, it means
there is no active driver account yet, ask your developer to set one up. Setting
up a new driver's account is not yet a button in your dashboard, so for now that
part still goes through your developer.

## Analytics

From the sidebar, go to Analytics. You can switch between weekly, monthly, and
yearly views, and pick which financial year to look at. It shows your revenue
over the year, your top clients, which products are selling the most, and how
this financial year compares to the last one. You can export any of this to a
CSV file (opens in Excel) using the export option on the page.

The dashboard home page also flags any client who is overdue for their next
order, based on how often they usually order, so you can follow up with them
before you lose the sale.
