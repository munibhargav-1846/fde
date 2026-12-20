CREATE DATABASE IF NOT EXISTS airbnb_analytics;
USE airbnb_analytics;
CREATE TABLE IF NOT EXISTS listings (
  listing_id BIGINT PRIMARY KEY,
  listing_name VARCHAR(500),
  neighbourhood_group VARCHAR(100),
  neighbourhood VARCHAR(150),
  latitude DECIMAL(10,7),
  longitude DECIMAL(10,7),
  room_type VARCHAR(100),
  room_type_code TINYINT,
  price DECIMAL(10,2),
  service_fee DECIMAL(10,2),
  minimum_nights INT,
  number_of_reviews INT,
  reviews_per_month DECIMAL(8,2),
  review_rate_number DECIMAL(4,2),
  availability_365 INT,
  construction_year SMALLINT,
  instant_bookable VARCHAR(10),
  cancellation_policy VARCHAR(40),
  host_identity_verified VARCHAR(30),
  host_listings_count INT,
  data_source VARCHAR(80) DEFAULT 'Airbnb_Open_Data.csv',
  INDEX idx_neighbourhood (neighbourhood),
  INDEX idx_room_type (room_type),
  INDEX idx_price (price)
);
