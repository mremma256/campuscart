# CampusCart demo script

A 10-minute walk through the whole journey: verified sign-up, buying with mobile money, escrow, hand-over, payout, disputes and the vendor back office.

**Before you start**

- Run `python manage.py seed_demo` (it runs automatically on every Render deploy). Every demo password is `cart12345`.
- On the free Render plan the first page can take about 50 seconds while the server wakes up. Open the site a minute before you present.
- Use two browser windows (one normal, one private) so you can be the buyer and the seller at the same time.

| Account | Role in the demo |
|---|---|
| `buyer@ucu.ac.ug` | Grace, the buyer |
| `techseller@ucu.ac.ug` | Sarah (Atim Gadgets), a seller |
| `hostelseller@ucu.ac.ug` | David (Moving-Out Sale), a seller |
| `admin@ucu.ac.ug` | CampusCart administrator |

## 1. The problem and the promise (home page, logged out)

1. Open the home page. Point out the banner: a student prototype with simulated payments.
2. Read the four pillars: verified students, mobile money checkout, escrow protection, tools for sellers.
3. Open **How escrow works**.

## 2. Verified accounts only

1. Click **Join with your UCU email** and try `someone@gmail.com`. The form refuses it: only `@ucu.ac.ug` addresses can register.
2. (Optional) Register with a new `@ucu.ac.ug` address. Show the "Check your university inbox" page and the yellow strip: until the email is confirmed, the account cannot buy or sell. (Locally the link is printed in the terminal.)

## 3. Searchable listings that don't disappear

1. Click **Browse**. Filter by **Laptops and electronics**, then search for `charger`, then sort by price.
2. Open the **HP EliteBook** listing: the photo gallery (click the thumbnails), condition, price, stock, the seller's verified badge and star rating, and the escrow reminder.

## 4. Buy with mobile money (as Grace)

1. Sign in as `buyer@ucu.ac.ug`. On a listing (for example the **Scientific calculator**), choose a safe zone, add a note and click **Buy now**. The order is placed and the stock is reserved.
2. Click **Pay**. Show MTN MoMo and Airtel Money; the number is checked against the network.
3. Click **Pay**. The **simulated phone** shows the mobile money prompt, and the page counts down until the prompt expires.
4. Type `0000` and press **Send**: "Wrong PIN, 2 attempts left", just like a real wallet.
5. Type any other 4-digit PIN and press **Send**. The phone says the request is being processed, and the steps on the left move to "processing". Wait a few seconds: the page updates by itself.
6. The confirmation **SMS** arrives with a transaction ID, and you're taken to the order: **Paid, held in escrow**. Point out the progress bar, the history and the **Money** panel with the SMS.
7. (Optional) Repeat with a number ending in `999` to show a payment that fails for lack of funds: nothing is charged and the buyer can try again.

## 5. Hand-over at a campus safe zone

1. In the other window, sign in as the seller of that item. The bell shows the new paid order.
2. Open **My shop → Incoming orders → Needs action**, open the order and click **Ready for hand-over**.
3. Back as Grace: the bell shows "ready to meet you at …". Open the order.

## 6. Approve: the seller is paid automatically

1. As Grace, click **I've inspected it: approve and pay the seller**.
2. A yellow banner says the network is sending the money to the seller. After a few seconds the page refreshes by itself: the order is **Completed**.
3. Sign in as the seller and open the order: the Money panel shows the payout SMS ("You have received UGX … from CAMPUSCART ESCROW").
4. As Grace again, rate the seller with stars and a comment. The rating appears on the seller's listings.

## 7. When something is wrong: disputes

1. As Grace, open **My orders** and the **Electric kettle** order (ready for hand-over). Open "Something wrong with the item?", type a reason and click **Reject and raise a dispute**. The money stays in escrow.
2. Sign in as `admin@ucu.ac.ug`. Open **Manage → Disputes**: there is also the seeded **Standing fan** dispute.
3. Open one, write a decision note and click **Uphold: refund the buyer** (or **Dismiss: pay the seller**). Show the refund in the Money panel.

## 8. The seller's back office

1. Sign in as `techseller@ucu.ac.ug` and open **My shop → Dashboard**: items in stock, orders needing action, sales this week, money in escrow, the order pipeline, low-stock warnings and the daily sales chart.
2. Open **Sales reconciliation**: every collection and payout matched to its order, with totals. Click **CSV** to download it for a spreadsheet.
3. Open **My listings** and edit the **HP EliteBook**: it has four photos. Choose another cover, tick one to remove, and add new photos (several at once, up to five in total; the form previews them and warns when there are too many).
4. Edit a price, restock, or pause an item.

## 9. Oversight

1. As the administrator, open **Manage → Transaction ledger**: every mobile money movement on CampusCart, and the total held in escrow now.
2. Mention the housekeeping that runs on every deploy: unpaid orders are cancelled after 24 hours (the stock goes back on sale), and slow hand-overs get reminders.

## 10. Wrap-up

Verified students, mobile money, escrow and real seller tools replace WhatsApp statuses and noticeboards. Next steps: real MTN MoMo and Airtel Money sandbox adapters behind the same provider interface.
