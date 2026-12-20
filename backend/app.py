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
    by_area=query('SELECT neighbourhood_group label, ROUND(AVG(price),0) value FROM listings GROUP BY neighbourhood_group ORDER BY value DESC LIMIT 8')
    room=query('SELECT room_type label, COUNT(*) value FROM listings GROUP BY room_type ORDER BY value DESC')
    availability=query("SELECT CASE WHEN availability_365=0 THEN 'No days' WHEN availability_365<=90 THEN '1–90 days' WHEN availability_365<=180 THEN '91–180 days' WHEN availability_365<=270 THEN '181–270 days' ELSE '271–365 days' END label, COUNT(*) value FROM listings GROUP BY label ORDER BY MIN(availability_365)")
    price=query("SELECT CASE WHEN price<100 THEN 'Under $100' WHEN price<200 THEN '$100–199' WHEN price<300 THEN '$200–299' WHEN price<500 THEN '$300–499' ELSE '$500+' END label, COUNT(*) value FROM listings GROUP BY label ORDER BY MIN(price)")
    return jsonify({'price_by_area':by_area,'room_types':room,'availability':availability,'price_bands':price})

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
