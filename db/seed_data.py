"""Static seed content: organizations, stores, users, products and customers."""

from dataclasses import dataclass, field

CATEGORIES = [
    "Beer",
    "Spirits",
    "Wine",
    "Soft Drinks",
    "Snacks",
    "Biscuits",
    "Chocolates",
    "Milk",
    "Dairy Products",
    "Staples",
]
AGE_RESTRICTED = {"Beer", "Spirits", "Wine"}

# name | category | brand | size | cost | standard price | store keys | popularity | reorder level
# Popularity is the relative chance of being picked for an order line. 0 = never picked at random.
ORG1_PRODUCTS = """
Kingfisher Premium Beer 650ml|Beer|Kingfisher|650ml|130|170|L|14|48
Kingfisher Strong Beer 650ml|Beer|Kingfisher|650ml|135|175|L|12|48
Tuborg Strong Beer 650ml|Beer|Tuborg|650ml|132|175|L|8|36
Budweiser Beer 330ml|Beer|Budweiser|330ml|105|140|L|7|36
Heineken Beer 330ml|Beer|Heineken|330ml|115|155|L|5|24
Bira 91 White 330ml|Beer|Bira 91|330ml|100|135|L|5|24
Old Monk Rum 750ml|Spirits|Old Monk|750ml|420|540|L|6|12
Bacardi White Rum 750ml|Spirits|Bacardi|750ml|780|980|L|2|8
McDowells No1 Whisky 750ml|Spirits|McDowells|750ml|480|620|L|4|12
Royal Stag Whisky 750ml|Spirits|Royal Stag|750ml|640|820|L|3|12
Blenders Pride Whisky 750ml|Spirits|Blenders Pride|750ml|880|1120|L|2|10
Johnnie Walker Black Label 750ml|Spirits|Johnnie Walker|750ml|2900|3600|L|0|3
Magic Moments Vodka 750ml|Spirits|Magic Moments|750ml|520|680|L|3|10
Smirnoff Vodka 750ml|Spirits|Smirnoff|750ml|900|1150|L|1|8
Sula Shiraz Red Wine 750ml|Wine|Sula|750ml|640|850|L|2|8
Sula Chenin Blanc 750ml|Wine|Sula|750ml|620|820|L|1|8
Fratelli Classic Red 750ml|Wine|Fratelli|750ml|560|740|L|1|6
Ice Cube Bag 1kg|Soft Drinks|Local|1kg|18|30|L|8|20
Bisleri Soda 750ml|Soft Drinks|Bisleri|750ml|14|20|LS|12|40
Coca-Cola 500ml|Soft Drinks|Coca-Cola|500ml|32|40|LS|12|40
Coca-Cola 1L|Soft Drinks|Coca-Cola|1L|52|65|LS|8|30
Thums Up 750ml|Soft Drinks|Thums Up|750ml|36|45|LS|9|40
Sprite 750ml|Soft Drinks|Sprite|750ml|36|45|LS|7|30
Pepsi 500ml|Soft Drinks|Pepsi|500ml|31|40|S|6|30
Frooti Mango 600ml|Soft Drinks|Frooti|600ml|30|38|S|6|24
Red Bull 250ml|Soft Drinks|Red Bull|250ml|100|125|LS|3|24
Kinley Water 1L|Soft Drinks|Kinley|1L|13|20|LS|10|60
Lays Classic 52g|Snacks|Lays|52g|16|20|LS|12|50
Lays Magic Masala 52g|Snacks|Lays|52g|16|20|LS|14|50
Kurkure Masala Munch 90g|Snacks|Kurkure|90g|16|20|S|11|50
Bingo Mad Angles 72g|Snacks|Bingo|72g|16|20|LS|7|40
Haldiram Bhujia 200g|Snacks|Haldiram|200g|44|55|S|8|40
Haldiram Aloo Bhujia 200g|Snacks|Haldiram|200g|44|55|S|7|30
Haldiram Moong Dal 200g|Snacks|Haldiram|200g|46|58|S|5|30
Haldiram Salted Peanuts 200g|Snacks|Haldiram|200g|42|54|LS|6|30
Balaji Wafers 150g|Snacks|Balaji|150g|32|40|S|5|30
Act II Popcorn 70g|Snacks|Act II|70g|24|30|S|4|20
Maggi Noodles 70g|Snacks|Maggi|70g|11|14|S|22|250
Yippee Noodles 60g|Snacks|Sunfeast|60g|10|13|S|9|60
Top Ramen Curry 70g|Snacks|Top Ramen|70g|11|14|S|4|40
Parle-G 250g|Biscuits|Parle|250g|20|25|S|13|60
Good Day Cashew 200g|Biscuits|Britannia|200g|28|35|S|8|40
Marie Gold 250g|Biscuits|Britannia|250g|28|35|S|6|40
Bourbon Biscuits 150g|Biscuits|Britannia|150g|24|30|S|6|30
Oreo Vanilla 120g|Biscuits|Oreo|120g|28|35|S|7|30
Hide and Seek 120g|Biscuits|Parle|120g|24|30|S|5|30
Monaco Salted 200g|Biscuits|Parle|200g|24|30|S|5|30
Dairy Milk 50g|Chocolates|Cadbury|50g|36|45|S|9|40
Dairy Milk Silk 60g|Chocolates|Cadbury|60g|64|80|S|6|30
KitKat 37g|Chocolates|Nestle|37g|24|30|S|8|40
5 Star 40g|Chocolates|Cadbury|40g|16|20|S|7|40
Perk 22g|Chocolates|Cadbury|22g|8|10|S|6|40
Amul Dark Chocolate 150g|Chocolates|Amul|150g|110|140|S|3|15
Amul Taaza Milk 1L|Milk|Amul|1L|48|56|D|24|80
Amul Gold Milk 500ml|Milk|Amul|500ml|29|34|D|20|100
Amul Cow Milk 500ml|Milk|Amul|500ml|25|29|D|12|60
Mother Dairy Full Cream Milk 1L|Milk|Mother Dairy|1L|58|68|D|12|60
Mother Dairy Toned Milk 500ml|Milk|Mother Dairy|500ml|24|28|D|11|60
Chitale Buffalo Milk 1L|Milk|Chitale|1L|62|72|D|9|40
Amul Masti Dahi 400g|Dairy Products|Amul|400g|30|36|D|13|50
Chitale Dahi 500g|Dairy Products|Chitale|500g|40|48|D|7|30
Amul Butter 100g|Dairy Products|Amul|100g|50|60|D|9|40
Amul Butter 500g|Dairy Products|Amul|500g|245|290|D|3|15
Mother Dairy Paneer 200g|Dairy Products|Mother Dairy|200g|72|90|D|9|30
Amul Malai Paneer 200g|Dairy Products|Amul|200g|74|92|D|7|30
Amul Pure Ghee 1L|Dairy Products|Amul|1L|560|660|D|3|15
Gowardhan Ghee 500ml|Dairy Products|Gowardhan|500ml|290|345|D|3|15
Amul Cheese Slices 200g|Dairy Products|Amul|200g|118|145|D|4|20
Britannia Cheese Cubes 200g|Dairy Products|Britannia|200g|112|138|D|0|20
Amul Buttermilk 500ml|Dairy Products|Amul|500ml|12|16|D|10|60
Amul Lassi 200ml|Dairy Products|Amul|200ml|16|20|D|9|50
Amul Kool Kesar 200ml|Dairy Products|Amul|200ml|24|30|D|0|30
"""

ORG2_PRODUCTS = """
Coca-Cola 500ml|Soft Drinks|Coca-Cola|500ml|33|44|G|9|30
Coca-Cola 1L|Soft Drinks|Coca-Cola|1L|54|72|G|6|20
Thums Up 750ml|Soft Drinks|Thums Up|750ml|37|49|G|6|20
Kinley Water 1L|Soft Drinks|Kinley|1L|12|21|G|8|40
Lays Classic 52g|Snacks|Lays|52g|15|22|G|8|30
Maggi Noodles 70g|Snacks|Maggi|70g|11|16|G|12|60
Haldiram Bhujia 200g|Snacks|Haldiram|200g|45|62|G|5|20
Parle-G 250g|Biscuits|Parle|250g|20|28|G|10|40
Good Day Cashew 200g|Biscuits|Britannia|200g|28|39|G|5|20
Dairy Milk 50g|Chocolates|Cadbury|50g|36|48|G|6|30
Amul Taaza Milk 1L|Milk|Amul|1L|49|61|G|14|40
Amul Butter 100g|Dairy Products|Amul|100g|51|66|G|5|20
Aashirvaad Atta 5kg|Staples|Aashirvaad|5kg|215|265|G|7|20
India Gate Basmati Rice 5kg|Staples|India Gate|5kg|480|590|G|4|10
Tata Salt 1kg|Staples|Tata|1kg|22|29|G|8|30
Fortune Sunflower Oil 1L|Staples|Fortune|1L|120|149|G|7|20
Toor Dal 1kg|Staples|Local|1kg|130|165|G|6|20
Sugar 1kg|Staples|Local|1kg|40|49|G|9|30
Surf Excel 1kg|Staples|Surf Excel|1kg|118|145|G|4|15
Red Label Tea 500g|Staples|Brooke Bond|500g|210|255|G|4|12
"""

# name | phone | type | status (1 active, 2 blocked) | home store key
ORG1_ACCOUNTS = """
Ramesh Patil|9876543210|retail|1|S
Sunita Deshmukh|9876500001|retail|1|D
Anil Kale|9876500002|retail|1|D
Hotel Shivneri|9876500003|wholesale|1|D
Cafe Goodluck|9876500004|wholesale|1|D
Vijay Shinde|9876500005|retail|1|L
Prakash Joshi|9876500006|retail|2|L
Kavita Rane|9876500007|retail|1|S
Suresh Gaikwad|9876500008|retail|1|S
Suresh Bhosale|9876500009|retail|1|D
Sai Canteen|9876500010|wholesale|1|S
Deccan Bar and Grill|9876500011|wholesale|1|L
Meena Salunkhe|9876500012|retail|1|D
Rahul Chavan|9876500013|retail|1|L
Pooja Nikam|9876500014|retail|1|S
Annapurna Mess|9876500015|wholesale|1|D
Nilesh Wagh|9876500016|retail|2|S
Swati Phadke|9876500017|retail|1|D
Ajay Thorat|9876500018|retail|1|L
Blue Moon Lounge|9876500019|wholesale|2|L
Geeta Sawant|9876500020|retail|1|D
Kiran Mane|9876500021|retail|1|S
Campus Snack Bar|9876500022|wholesale|1|S
Ashok Londhe|9876500023|retail|2|D
Madhuri Apte|9876500024|retail|1|D
"""

ORG2_ACCOUNTS = """
Ramesh Yadav|9876543210|retail|1|G
Farhan Shaikh|9820000001|retail|1|G
Lata Mhatre|9820000002|retail|1|G
Dinesh Tiwari|9820000003|retail|1|G
Andheri Tiffins|9820000004|wholesale|1|G
Rekha Nair|9820000005|retail|2|G
Joseph Dsouza|9820000006|retail|1|G
Imran Qureshi|9820000007|retail|1|G
Star Canteen|9820000008|wholesale|1|G
Vandana Iyer|9820000009|retail|1|G
"""


@dataclass
class StoreSpec:
    key: str
    name: str
    store_type: str
    locations: list[str]  # the first one is the sale location
    orders: int
    max_qty: int  # per line, for retail customers
    sellers: list[str] = field(default_factory=list)
    price_factor: float = 1.0
    id: int = 0


@dataclass
class UserSpec:
    name: str
    email: str
    password: str
    role: str
    store_keys: str = ""


@dataclass
class OrgSpec:
    name: str
    city: str
    stores: list[StoreSpec]
    users: list[UserSpec]  # the first one is the owner
    products: str
    accounts: str


ORGS = [
    OrgSpec(
        name="Sharma Retail",
        city="Pune",
        stores=[
            StoreSpec(
                key="L",
                name="Sharma Liquor Point",
                store_type="liquor",
                locations=["Main shelf", "Cold room"],
                orders=350,
                max_qty=2,
                price_factor=1.1,
                sellers=["staff.liquor@sharma.test", "admin.multi@sharma.test"],
            ),
            StoreSpec(
                key="S",
                name="Sharma Snacks Corner",
                store_type="snacks",
                locations=["Main shelf", "Back godown"],
                orders=500,
                max_qty=4,
                sellers=["staff.snacks@sharma.test", "admin.multi@sharma.test"],
            ),
            StoreSpec(
                key="D",
                name="Sharma Dairy",
                store_type="dairy",
                locations=["Chiller", "Back room"],
                orders=800,
                max_qty=9,
                sellers=["admin.dairy@sharma.test", "owner@sharma.test"],
            ),
        ],
        users=[
            UserSpec("Rajesh Sharma", "owner@sharma.test", "Owner@123", "owner"),
            UserSpec("Deepa Kulkarni", "admin.dairy@sharma.test", "Admin@123", "admin", "D"),
            UserSpec("Manoj Pawar", "admin.multi@sharma.test", "Admin@123", "admin", "SL"),
            UserSpec("Sneha More", "staff.snacks@sharma.test", "Staff@123", "staff", "S"),
            UserSpec("Ganesh Jadhav", "staff.liquor@sharma.test", "Staff@123", "staff", "L"),
        ],
        products=ORG1_PRODUCTS,
        accounts=ORG1_ACCOUNTS,
    ),
    OrgSpec(
        name="Gupta Kirana",
        city="Mumbai",
        stores=[
            StoreSpec(
                key="G",
                name="Gupta General Store",
                store_type="general",
                locations=["Main shelf", "Back room"],
                orders=150,
                max_qty=4,
                sellers=["owner@gupta.test"],
            )
        ],
        users=[UserSpec("Mahesh Gupta", "owner@gupta.test", "Owner@123", "owner")],
        products=ORG2_PRODUCTS,
        accounts=ORG2_ACCOUNTS,
    ),
]

# Edge cases that tests and evals depend on ---------------------------------------------------

# (store key, product) -> stock per location, in the order of StoreSpec.locations.
STOCK_OVERRIDES: dict[tuple[str, str], tuple[int, int] | None] = {
    ("D", "Britannia Cheese Cubes 200g"): None,  # no inventory row at all: counts as 0
    ("S", "Haldiram Bhujia 200g"): (3, 120),  # low on the shelf, fine in total
    ("S", "Maggi Noodles 70g"): (60, 120),  # plenty of stock, but the reorder level is 250
    ("L", "Coca-Cola 500ml"): (8, 4),  # low here ...
    ("S", "Coca-Cola 500ml"): (90, 120),  # ... fine here
    ("D", "Amul Gold Milk 500ml"): (2, 0),  # daily item running out
    ("D", "Amul Taaza Milk 1L"): (95, 60),
    ("L", "Old Monk Rum 750ml"): (5, 3),
    ("S", "KitKat 37g"): (6, 9),
    ("D", "Amul Butter 500g"): (4, 5),
}
NEW_PRODUCT = "Amul Kool Kesar 200ml"  # added two days ago and already sold
EXPENSIVE_PRODUCT = "Johnnie Walker Black Label 750ml"  # highest price, sells once
# Huge cancelled and huge older-than-30-days orders. Never a real best seller.
TRAP_PRODUCTS = {
    "L": "Bira 91 White 330ml",
    "S": "Act II Popcorn 70g",
    "D": "Amul Cheese Slices 200g",
    "G": "Surf Excel 1kg",
}
