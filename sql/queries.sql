USE airbnb_analytics;

-- 1. Overall market KPIs
SELECT COUNT(*) AS total_listings, ROUND(AVG(price),2) AS average_price,
       MIN(price) AS lowest_price, MAX(price) AS highest_price
FROM listings;

-- 2. Average nightly price by neighbourhood group
SELECT neighbourhood_group, COUNT(*) AS listing_count, ROUND(AVG(price),2) AS average_price
FROM listings GROUP BY neighbourhood_group ORDER BY average_price DESC;

-- 3. Most common room categories
SELECT room_type, COUNT(*) AS listing_count,
       ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM listings),2) AS share_percent
FROM listings GROUP BY room_type ORDER BY listing_count DESC;

-- 4. Availability bands
SELECT CASE WHEN availability_365=0 THEN '0 days'
            WHEN availability_365<=90 THEN '1-90 days'
            WHEN availability_365<=180 THEN '91-180 days'
            WHEN availability_365<=270 THEN '181-270 days'
            ELSE '271-365 days' END AS availability_band,
       COUNT(*) AS listing_count
FROM listings GROUP BY availability_band;

-- 5. Top neighbourhoods by listing count
SELECT neighbourhood, COUNT(*) AS listing_count, ROUND(AVG(price),2) AS average_price
FROM listings WHERE neighbourhood<>'Unknown'
GROUP BY neighbourhood ORDER BY listing_count DESC LIMIT 10;

-- 6. Price and review relationship by room category
SELECT room_type, ROUND(AVG(price),2) AS average_price,
       ROUND(AVG(number_of_reviews),2) AS average_reviews,
       ROUND(AVG(reviews_per_month),2) AS reviews_per_month
FROM listings GROUP BY room_type ORDER BY average_price DESC;

-- 7. Highly reviewed listings
SELECT listing_name, neighbourhood, room_type, price, number_of_reviews
FROM listings ORDER BY number_of_reviews DESC LIMIT 10;

-- 8. Listings with high yearly availability
SELECT listing_id, listing_name, neighbourhood, room_type, availability_365, price
FROM listings WHERE availability_365>=300 ORDER BY availability_365 DESC LIMIT 20;
