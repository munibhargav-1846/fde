# Clean the supplied Airbnb CSV and load it into an ONLINE MySQL database.
import os, re, sys
from pathlib import Path
import numpy as np
import pandas as pd
import mysql.connector
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
CSV_PATH = ROOT / 'data' / 'Airbnb_Open_Data.csv'


def money_to_number(series):
    cleaned = series.astype(str).str.replace(r'[$,]', '', regex=True).str.strip()
    cleaned = cleaned.replace({'nan': np.nan, 'None': np.nan, '': np.nan})
    return pd.to_numeric(cleaned, errors='coerce')


def clean_data(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.drop_duplicates(subset=['id']).copy()
    df['price'] = money_to_number(df['price'])
    df['service fee'] = money_to_number(df['service fee'])
    # Standardize text categories and fill unknown labels explicitly.
    for col in ['neighbourhood group', 'neighbourhood', 'room type', 'cancellation_policy', 'instant_bookable', 'host_identity_verified']:
        df[col] = df[col].astype('string').str.strip()
        df[col] = df[col].replace({'': pd.NA, 'nan': pd.NA, 'None': pd.NA})
    df['neighbourhood group'] = df['neighbourhood group'].fillna('Unknown').str.title()
    df['neighbourhood'] = df['neighbourhood'].fillna('Unknown').str.title()
    df['room type'] = df['room type'].fillna('Unknown').str.strip()
    df['cancellation_policy'] = df['cancellation_policy'].fillna('Unknown').str.lower()
    df['instant_bookable'] = df['instant_bookable'].fillna('Unknown').str.lower()
    df['host_identity_verified'] = df['host_identity_verified'].fillna('Unknown').str.lower()
    # Numeric fields: invalid values become missing, then are imputed with medians.
    numeric = ['lat','long','Construction year','price','service fee','minimum nights','number of reviews','reviews per month','review rate number','calculated host listings count','availability 365']
    for c in numeric:
        df[c] = pd.to_numeric(df[c], errors='coerce')
        if df[c].notna().any(): df[c] = df[c].fillna(df[c].median())
        else: df[c] = df[c].fillna(0)
    # Remove impossible values and cap extreme numeric outliers using IQR fences.
    df['price'] = df['price'].clip(lower=0)
    df['minimum nights'] = df['minimum nights'].clip(lower=1)
    df['number of reviews'] = df['number of reviews'].clip(lower=0)
    df['availability 365'] = df['availability 365'].clip(0,365)
    for c in ['price','service fee','minimum nights','number of reviews','reviews per month']:
        q1, q3 = df[c].quantile([0.25,0.75]); iqr=q3-q1
        if iqr > 0:
            df[c] = df[c].clip(lower=q1 - 1.5*iqr, upper=q3 + 1.5*iqr)
    df['Construction year'] = df['Construction year'].round().clip(1900, 2035)
    df['room_type_code'] = pd.Categorical(df['room type']).codes
    # Keep only columns needed for the dashboard and SQL analysis.
    out = pd.DataFrame({
      'listing_id': pd.to_numeric(df['id'], errors='coerce').fillna(0).astype('int64'),
      'listing_name': df['NAME'].fillna('Untitled listing').astype(str).str.slice(0,500),
      'neighbourhood_group': df['neighbourhood group'].astype(str).str.slice(0,100),
      'neighbourhood': df['neighbourhood'].astype(str).str.slice(0,150),
      'latitude': df['lat'], 'longitude': df['long'],
      'room_type': df['room type'].astype(str).str.slice(0,100),
      'room_type_code': df['room_type_code'].astype(int),
      'price': df['price'].round(2), 'service_fee': df['service fee'].round(2),
      'minimum_nights': df['minimum nights'].round().astype(int),
      'number_of_reviews': df['number of reviews'].round().astype(int),
      'reviews_per_month': df['reviews per month'].round(2),
      'review_rate_number': df['review rate number'].round(2),
      'availability_365': df['availability 365'].round().astype(int),
      'construction_year': df['Construction year'].round().astype(int),
      'instant_bookable': df['instant_bookable'].astype(str).str.slice(0,10),
      'cancellation_policy': df['cancellation_policy'].astype(str).str.slice(0,40),
      'host_identity_verified': df['host_identity_verified'].astype(str).str.slice(0,30),
      'host_listings_count': df['calculated host listings count'].round().astype(int)
    })
    out = out.drop_duplicates(subset=['listing_id'])
    return out


def main():
    if not CSV_PATH.exists(): raise FileNotFoundError(f'Place Airbnb_Open_Data.csv in {CSV_PATH.parent}')
    df = pd.read_csv(CSV_PATH, low_memory=False)
    cleaned = clean_data(df)
    cleaned.to_csv(ROOT/'data'/'airbnb_cleaned.csv', index=False)
    cfg = dict(host=os.getenv('MYSQL_HOST'), port=int(os.getenv('MYSQL_PORT','3306')), user=os.getenv('MYSQL_USER'), password=os.getenv('MYSQL_PASSWORD'), database=os.getenv('MYSQL_DATABASE','airbnb_analytics'))
    missing=[k for k in ['host','user','password'] if not cfg[k]]
    if missing: raise SystemExit('Set MYSQL_HOST, MYSQL_USER and MYSQL_PASSWORD in your .env file first.')
    conn = mysql.connector.connect(
    **cfg,
    ssl_disabled=os.getenv('MYSQL_SSL', 'true').lower() != 'true',
    connection_timeout=60,
    read_timeout=120,
    write_timeout=120,
    autocommit=False
)
    cur=conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS listings (
      listing_id BIGINT PRIMARY KEY, listing_name VARCHAR(500), neighbourhood_group VARCHAR(100), neighbourhood VARCHAR(150),
      latitude DECIMAL(10,7), longitude DECIMAL(10,7), room_type VARCHAR(100), room_type_code TINYINT,
      price DECIMAL(10,2), service_fee DECIMAL(10,2), minimum_nights INT, number_of_reviews INT,
      reviews_per_month DECIMAL(8,2), review_rate_number DECIMAL(4,2), availability_365 INT,
      construction_year SMALLINT, instant_bookable VARCHAR(10), cancellation_policy VARCHAR(40),
      host_identity_verified VARCHAR(30), host_listings_count INT, data_source VARCHAR(80) DEFAULT 'Airbnb_Open_Data.csv',
      INDEX idx_neighbourhood (neighbourhood), INDEX idx_room_type (room_type), INDEX idx_price (price))''')
    cur.execute('DELETE FROM listings')
    sql='''INSERT INTO listings (listing_id,listing_name,neighbourhood_group,neighbourhood,latitude,longitude,room_type,room_type_code,price,service_fee,minimum_nights,number_of_reviews,reviews_per_month,review_rate_number,availability_365,construction_year,instant_bookable,cancellation_policy,host_identity_verified,host_listings_count) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)'''
    rows=[]
    for r in cleaned.itertuples(index=False, name=None):
      vals=[]
      for v in r:
        if pd.isna(v): vals.append(None)
        elif isinstance(v, np.generic): vals.append(v.item())
        else: vals.append(v)
      rows.append(tuple(vals))
    # Insert in small batches to avoid oversized queries/timeouts on online MySQL.
    batch_size = 250
    total = len(rows)
    for start in range(0, total, batch_size):
      batch = rows[start:start + batch_size]
      cur.executemany(sql, batch)
      conn.commit()
      print(f'Inserted {min(start + len(batch), total):,} / {total:,} rows')
    print(f'Original rows: {len(df):,} | Cleaned rows loaded: {len(cleaned):,}')
    print('Online MySQL table `listings` is ready.')
    cur.close(); conn.close()

if __name__=='__main__': main()
