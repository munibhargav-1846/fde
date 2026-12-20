import os
from decimal import Decimal
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import mysql.connector
from dotenv import load_dotenv

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT,'.env'))
app=Flask(__name__, static_folder=os.path.join(ROOT,'frontend'), static_url_path='')
CORS(app)

def db():
    return mysql.connector.connect(host=os.getenv('MYSQL_HOST'),port=int(os.getenv('MYSQL_PORT','3306')),user=os.getenv('MYSQL_USER'),password=os.getenv('MYSQL_PASSWORD'),database=os.getenv('MYSQL_DATABASE','airbnb_analytics'),ssl_disabled=os.getenv('MYSQL_SSL','true').lower()!='true')

def query(sql, params=()):
    conn=db(); cur=conn.cursor(dictionary=True)
    try:
        cur.execute(sql,params); rows=cur.fetchall(); return [{k:(float(v) if isinstance(v, Decimal) else v) for k,v in row.items()} for row in rows]
    finally: cur.close(); conn.close()

@app.get('/')
def home(): return send_from_directory(app.static_folder,'index.html')

@app.get('/api/health')
def health():
    try:
        rows=query('SELECT COUNT(*) AS total FROM listings')
        return jsonify({'status':'ok','database':'online MySQL','listings':int(rows[0]['total'])})
    except Exception as e: return jsonify({'status':'error','message':str(e)}),503

@app.get('/api/overview')
def overview():
    r=query('''SELECT COUNT(*) total_listings, ROUND(AVG(price),0) avg_price, ROUND(MIN(price),0) min_price,
      ROUND(MAX(price),0) max_price, ROUND(AVG(availability_365),0) avg_availability,
      SUM(CASE WHEN availability_365>0 THEN 1 ELSE 0 END) available_listings,
      COUNT(DISTINCT neighbourhood) neighbourhoods FROM listings''')[0]
    return jsonify({k:(float(v) if v is not None else 0) for k,v in r.items()})

@app.get('/api/charts')
def charts():
    # Five datasets used by the market-pattern charts. All values come from listings.
    market_volume=query("""SELECT neighbourhood label, COUNT(*) value
        FROM listings WHERE neighbourhood IS NOT NULL AND neighbourhood<>'' AND neighbourhood<>'Unknown'
        GROUP BY neighbourhood ORDER BY value DESC LIMIT 10""")

    price_histogram=query("""SELECT
        CASE
          WHEN price < 50 THEN '$0–49'
          WHEN price < 100 THEN '$50–99'
          WHEN price < 150 THEN '$100–149'
          WHEN price < 200 THEN '$150–199'
          WHEN price < 250 THEN '$200–249'
          WHEN price < 300 THEN '$250–299'
          WHEN price < 400 THEN '$300–399'
          WHEN price < 500 THEN '$400–499'
          WHEN price < 750 THEN '$500–749'
          ELSE '$750+'
        END AS label, COUNT(*) AS value,
        CASE WHEN price < 50 THEN 0 WHEN price < 100 THEN 1 WHEN price < 150 THEN 2
          WHEN price < 200 THEN 3 WHEN price < 250 THEN 4 WHEN price < 300 THEN 5
          WHEN price < 400 THEN 6 WHEN price < 500 THEN 7 WHEN price < 750 THEN 8 ELSE 9 END AS bucket
        FROM listings WHERE price IS NOT NULL AND price > 0
        GROUP BY label, bucket ORDER BY bucket""")

    # Pull valid nightly prices by borough and calculate five-number summaries in Python.
    price_rows=query("SELECT neighbourhood_group AS label, price AS value FROM listings WHERE price>0 AND neighbourhood_group IS NOT NULL AND neighbourhood_group<>'Unknown' ORDER BY neighbourhood_group, price")
    groups={}
    for row in price_rows: groups.setdefault(str(row['label']), []).append(float(row['value']))
    price_by_market=[]
    for label, values in groups.items():
        if not values: continue
        values.sort(); n=len(values)
        def quantile(q):
            pos=(n-1)*q; lo=int(pos); hi=min(lo+1,n-1); frac=pos-lo
            return round(values[lo]*(1-frac)+values[hi]*frac,2)
        price_by_market.append({'label':label,'min':round(values[0],2),'q1':quantile(.25),'median':quantile(.5),'q3':quantile(.75),'max':round(values[-1],2),'count':n})
    price_by_market.sort(key=lambda x:x['median'], reverse=True)

    host_portfolio=query("""SELECT
        CASE WHEN host_listings_count<=1 THEN '1'
             WHEN host_listings_count=2 THEN '2'
             WHEN host_listings_count=3 THEN '3'
             WHEN host_listings_count<=5 THEN '4–5'
             WHEN host_listings_count<=10 THEN '6–10'
             WHEN host_listings_count<=20 THEN '11–20'
             ELSE '21+' END AS label,
        COUNT(*) AS value,
        CASE WHEN host_listings_count<=1 THEN 1 WHEN host_listings_count=2 THEN 2
             WHEN host_listings_count=3 THEN 3 WHEN host_listings_count<=5 THEN 4
             WHEN host_listings_count<=10 THEN 5 WHEN host_listings_count<=20 THEN 6 ELSE 7 END AS bucket
        FROM listings WHERE host_listings_count IS NOT NULL AND host_listings_count>0
        GROUP BY label,bucket ORDER BY bucket""")
    host_portfolio=[{'label':r['label'],'value':int(r['value'])} for r in host_portfolio]

    rating_reviews=query("""SELECT number_of_reviews AS x, review_rate_number AS y
        FROM listings WHERE number_of_reviews>=0 AND review_rate_number BETWEEN 0 AND 5
        AND review_rate_number IS NOT NULL ORDER BY listing_id LIMIT 12000""")
    rating_reviews=[{'x':float(r['x'] or 0),'y':float(r['y'] or 0)} for r in rating_reviews]
    return jsonify({'market_volume':market_volume,'price_histogram':price_histogram,
                    'price_by_market':price_by_market,'host_portfolio':host_portfolio,
                    'rating_reviews':rating_reviews})

@app.get('/api/insights')
def insights():
    top=query("SELECT neighbourhood, COUNT(*) listings, ROUND(AVG(price),0) avg_price FROM listings WHERE neighbourhood<>'Unknown' GROUP BY neighbourhood ORDER BY listings DESC LIMIT 8")
    expensive=query('SELECT listing_name, neighbourhood, room_type, ROUND(price,0) price FROM listings ORDER BY price DESC LIMIT 8')
    rooms=query('SELECT room_type, COUNT(*) listings, ROUND(AVG(price),0) avg_price, ROUND(AVG(availability_365),0) avg_availability FROM listings GROUP BY room_type ORDER BY listings DESC')
    return jsonify({'top_neighbourhoods':top,'price_leaders':expensive,'room_summary':rooms})

@app.get('/api/listings')
def listings():
    search=request.args.get('q','').strip()[:80]
    room=request.args.get('room','').strip()[:100]
    page=max(1,int(request.args.get('page',1))); limit=min(25,max(5,int(request.args.get('limit',10))))
    where=[]; params=[]
    if search: where.append('(neighbourhood LIKE %s OR neighbourhood_group LIKE %s OR listing_name LIKE %s)'); params += [f'%{search}%']*3
    if room: where.append('room_type=%s'); params.append(room)
    clause=(' WHERE '+' AND '.join(where)) if where else ''
    total=query('SELECT COUNT(*) total FROM listings'+clause,params)[0]['total']
    rows=query('SELECT listing_id, listing_name, neighbourhood_group, neighbourhood, room_type, price, availability_365, number_of_reviews FROM listings'+clause+' ORDER BY number_of_reviews DESC LIMIT %s OFFSET %s',params+[limit,(page-1)*limit])
    return jsonify({'rows':rows,'total':int(total),'page':page,'pages':max(1,(int(total)+limit-1)//limit)})

@app.get('/api/filters')
def filters(): return jsonify({'rooms':[r['room_type'] for r in query('SELECT DISTINCT room_type FROM listings ORDER BY room_type')]})

if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT','5000')),debug=True)
