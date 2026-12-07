-- AutoDeal Concierge Synthetic Inventory Schema (SQLite WAL mode)

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS vehicles (
    vin TEXT PRIMARY KEY NOT NULL,
    dealer_name TEXT NOT NULL,
    dealer_city TEXT NOT NULL,
    dealer_region TEXT NOT NULL,
    year INTEGER NOT NULL,
    make TEXT NOT NULL DEFAULT 'Audi',
    model TEXT NOT NULL,
    trim TEXT NOT NULL,
    body_style TEXT NOT NULL,
    exterior_color TEXT NOT NULL,
    interior_color TEXT NOT NULL,
    engine TEXT NOT NULL,
    transmission TEXT NOT NULL,
    drivetrain TEXT NOT NULL,
    mileage INTEGER NOT NULL DEFAULT 12,
    condition TEXT NOT NULL DEFAULT 'NEW',
    stock_number TEXT NOT NULL,
    msrp REAL NOT NULL,
    current_price REAL NOT NULL,
    original_price REAL NOT NULL,
    dealer_website_price REAL,
    price_discrepancy REAL NOT NULL DEFAULT 0.0,
    listing_url TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    estimated_days_on_lot INTEGER NOT NULL,
    availability_status TEXT NOT NULL DEFAULT 'ON_SITE',
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    has_sport_package INTEGER NOT NULL DEFAULT 0,
    has_massage_seats INTEGER NOT NULL DEFAULT 0,
    wheel_size INTEGER NOT NULL DEFAULT 19,
    dealer_adds REAL NOT NULL DEFAULT 0.0,
    dealer_adds_description TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin TEXT NOT NULL,
    price REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'SYNDICATED_LISTING',
    recorded_at TEXT NOT NULL,
    FOREIGN KEY (vin) REFERENCES vehicles (vin) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS dealer_quotes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vin TEXT NOT NULL,
    dealer_name TEXT NOT NULL,
    quote_date TEXT NOT NULL,
    quoted_selling_price REAL NOT NULL,
    doc_fee REAL NOT NULL DEFAULT 85.0,
    mandatory_addons_cost REAL NOT NULL DEFAULT 0.0,
    sales_tax REAL NOT NULL,
    dmv_fees REAL NOT NULL,
    total_otd REAL NOT NULL,
    verdict TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (vin) REFERENCES vehicles (vin) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS negotiation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dealer_name TEXT NOT NULL,
    vin TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    direction TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'Email',
    stage TEXT NOT NULL DEFAULT 'Inquiry',
    summary TEXT NOT NULL,
    next_action TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (vin) REFERENCES vehicles (vin) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS watchlist (
    vin TEXT PRIMARY KEY NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (vin) REFERENCES vehicles (vin) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_vehicles_dealer ON vehicles (dealer_name);
CREATE INDEX IF NOT EXISTS idx_vehicles_model_trim ON vehicles (model, trim);
CREATE INDEX IF NOT EXISTS idx_vehicles_status ON vehicles (status);
CREATE INDEX IF NOT EXISTS idx_vehicles_price ON vehicles (current_price);
CREATE INDEX IF NOT EXISTS idx_price_history_vin_date ON price_history (vin, recorded_at);
CREATE INDEX IF NOT EXISTS idx_quotes_vin ON dealer_quotes (vin);
CREATE INDEX IF NOT EXISTS idx_neg_logs_vin ON negotiation_logs (vin);
