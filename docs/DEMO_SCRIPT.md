# Demo script (10 to 12 minutes)

Do [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md) first. Two windows are open: **owner** and **staff**.

## 1. One owner, three stores (2 min, owner)

Open **Dashboard** with "All my stores". Show:

- today's sales and number of bills
- revenue by store: Sharma Dairy is highest
- the split between cash, UPI, card and udhaar
- low stock items

> "Teeno dukaan ek screen par, abhi tak ki sale ke saath."

## 2. One store (30 sec, owner)

Choose **Sharma Dairy** in the store list at the top. All numbers change to that store.

## 3. Stock (1 min, owner)

1. **Inventory**, tick **Low stock only**.
2. **Amul Gold Milk 500ml** is nearly finished. Click **Add stock**, quantity `150`, **Save**.
3. It leaves the low stock list.

## 4. Billing at the counter (2 min, staff)

Staff land on **Billing** directly. Use only the keyboard:

1. Type `coke 500`, Enter.
2. Type `parle`, Enter.
3. F4, type `9876543210`, Enter. This is Ramesh Patil, and his present udhaar is shown. Remember the amount.
4. Alt+4 for **Udhaar**.
5. F9 saves the bill. Show the bill and **Print**.

## 5. The assistant knows about it (2 min, owner)

Choose **All my stores** again and open **Ask AI**:

```
aaj snacks store mein kitne bill bane?
```

```
Ramesh Patil ka udhaar kitna hai?
```

The answers include the bill made a minute ago.

## 6. More questions (2 min, owner)

```
kaunse store ki sales sabse zyada hai is mahine
```

```
liquor store mein low stock kya hai
```

```
Coke 500ml ka price snacks aur liquor store mein
```

```
is mahine kaunsa maal sabse zyada bika
```

Open **Show SQL** under one answer.

> "AI andaza nahi lagata. Aapke data par query chalata hai, aur data sirf padh sakta hai, badal nahi sakta."

## 7. Who sees what (1 min, staff)

Open **Ask AI** in the staff window:

```
aaj ka total revenue kitna hai
```

Not available for staff.

```
dairy store ka stock
```

No access to that store. Then open **Products**: staff have no cost price column. The owner does.

## 8. General questions (1 min, owner)

```
Pune mein kal baarish hogi?
```

```
Pune se Delhi flight kal
```

Say clearly that weather and flights show sample data in this version.
