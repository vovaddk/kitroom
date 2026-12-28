"""Invented people, equipment and problems."""

NAMES = [
    "Andrii Melnyk", "Beatriz Nunes", "Bohdan Hrytsenko", "Clara Weiss", "Daryna Polishchuk",
    "Denys Kravets", "Diogo Matos", "Eva Lindqvist", "Fedir Bondar", "Halyna Tkach",
    "Ihor Rudenko", "Ines Carvalho", "Ivan Zadorozhnyi", "Jonas Keller", "Kateryna Moroz",
    "Lesia Panchenko", "Liam Doyle", "Mariia Chorna", "Maksym Hnatiuk", "Miguel Rocha",
    "Mykola Sydorenko", "Nadiia Boiko", "Nazar Oliinyk", "Nina Hoffmann", "Oksana Lytvyn",
    "Oleh Stetsenko", "Orest Vasylenko", "Paula Teixeira", "Pavlo Dmytruk", "Roksolana Hnat",
    "Ruslan Yurchenko", "Sara Pinto", "Serhii Kovtun", "Solomiia Baran", "Taras Zinchenko",
    "Tiago Correia", "Tymofii Shvets", "Uliana Kostiuk", "Viktor Panas", "Yana Marchuk",
]  # fmt: skip

JOBS = [
    ("Engineering", "Software engineer"),
    ("Engineering", "QA engineer"),
    ("Sales", "Account manager"),
    ("Finance", "Accountant"),
    ("Design", "Illustrator"),
    ("People", "Recruiter"),
    ("Support", "Support agent"),
]

# category, manufacturer, name, pieces, years of warranty
MODELS = [
    ("Laptop", "Dell", "Latitude 5450", 24, 3),
    ("Laptop", "Lenovo", "ThinkPad T14", 18, 3),
    ("Laptop", "Apple", "MacBook Pro 14", 14, 1),
    ("Monitor", "Dell", "P2724D", 34, 3),
    ("Monitor", "LG", "27UP850", 18, 2),
    ("Phone", "Samsung", "Galaxy A55", 16, 2),
    ("Phone", "Apple", "iPhone 15", 8, 1),
    ("Headset", "Jabra", "Evolve2 65", 34, 2),
    ("Headset", "Logitech", "Zone Vibe 100", 22, 2),
    ("Dock", "Dell", "WD22TB4", 26, 3),
    ("Dock", "CalDigit", "TS4", 12, 2),
    ("Projector", "Epson", "EB-FH52", 4, 3),
]

STORIES = [
    {
        "kind": "problem", "about": "Laptop",
        "title": "The external screen goes black after sleep",
        "text": "After lunch the laptop wakes up but the second screen stays black. "
        "Pulling the cable out and in again helps for an hour.",
        "note": "Looks like the firmware of the dock, not the laptop.",
        "answer": "I will update the dock firmware today. Please leave the laptop plugged in.",
    },
    {
        "kind": "problem", "about": "Headset",
        "title": "Colleagues cannot hear me in calls",
        "text": "The microphone works in the settings but is silent in calls.",
        "note": "Second report about this model this month.",
        "answer": "Please check which microphone is chosen in the call itself.",
    },
    {
        "kind": "request", "about": "",
        "title": "A second monitor for my desk",
        "text": "I compare drawings all day and one screen is not enough.",
        "note": "Approved by the head of the department.",
        "answer": "We have one in stock. I will bring it tomorrow morning.",
    },
    {
        "kind": "problem", "about": "Laptop",
        "title": "The battery lasts less than an hour",
        "text": "It used to last a whole day. Now it dies during one meeting.",
        "note": "Battery health 61 %. Covered by the warranty.",
        "answer": "The battery is worn out. A new one arrives on Thursday.",
    },
    {
        "kind": "problem", "about": "Phone",
        "title": "The phone does not charge",
        "text": "I tried two cables and two sockets.",
        "note": "Lint in the port, as usual.",
        "answer": "Please bring it to the storeroom, it takes five minutes.",
    },
    {
        "kind": "request", "about": "",
        "title": "Access to the shared drive of Finance",
        "text": "I am joining the budget project on Monday.",
        "note": "Waiting for a word from the owner of the folder.",
        "answer": "Done. Sign out and in again to see the folder.",
    },
    {
        "kind": "problem", "about": "Laptop",
        "title": "The fan is loud all day",
        "text": "Even with only the browser open it sounds like a hair dryer.",
        "note": "Dust. Put this model on the list for a yearly cleaning.",
        "answer": "I cleaned the fan and turned off a stuck update.",
    },
]  # fmt: skip
