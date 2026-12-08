"""
Sarawak Tech-Trust Barometer (STTB) - Back-End Application Programming Interface (API)
-------------------------------------------------------------------------------------
This module implements the Application Layer (Back-End API) of the STTB 3-tier architecture
as defined in Chapter 3 (Section 3.4.4 & Sprints 2-3 of the Thesis).

It serves:
1. Real-time district-level digital trust scores, pillar breakdowns, and geographic coordinates
   for the Interactive Map Visualisation Architecture (Section 3.4.4).
2. GeoJSON-formatted boundary and coordinate metadata for Sarawak administrative divisions.
3. Dashboard aggregate statistics and multi-pillar analytics.
4. Standalone lightweight HTTP REST API endpoints (/api/map/districts, /api/dashboard/stats).
"""

import os
import sys
import json
import sqlite3
import numpy as np
from datetime import datetime

# Path resolution to Backend directory
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

import survey

DB_FILE = os.path.join(BASE_DIR, "sttb.db")

# -----------------------------------------------------------------------------
# GEOGRAPHIC COORDINATES FOR SARAWAK'S 12 ADMINISTRATIVE DIVISIONS
# -----------------------------------------------------------------------------
SARAWAK_DIVISIONS = {
    "Kuching": {"lat": 1.5533, "lon": 110.3592},
    "Samarahan": {"lat": 1.4842, "lon": 110.4988},
    "Serian": {"lat": 1.1687, "lon": 110.5692},
    "Sri Aman": {"lat": 1.2333, "lon": 111.5000},
    "Betong": {"lat": 1.4167, "lon": 111.5333},
    "Sarikei": {"lat": 2.1167, "lon": 111.5167},
    "Sibu": {"lat": 2.3000, "lon": 111.8333},
    "Kapit": {"lat": 2.0167, "lon": 112.9333},
    "Mukah": {"lat": 2.9000, "lon": 112.0833},
    "Bintulu": {"lat": 3.1667, "lon": 113.0333},
    "Miri": {"lat": 4.3833, "lon": 113.9833},
    "Limbang": {"lat": 4.7500, "lon": 115.0000}
}


def get_db_connection():
    """Establish SQLite connection with Row factory."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


# -----------------------------------------------------------------------------
# 1. MAP VISUALISATION API: Real-Time District Trust Analytics
# -----------------------------------------------------------------------------
def get_district_map_data(filters=None):
    """
    Back-end API function serving real-time district-level STTB trust scores,
    pillar averages, and geographic coordinates for the Map Visualisation Architecture
    (Chapter 3, Section 3.4.4).
    
    Parameters:
    - filters (dict, optional): Demographic filters e.g. {'gender': 'Female', 'occupation': 'Student'}
    
    Returns:
    - dict: Standardized API payload with status, timestamp, summary, and division data.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            r.district,
            COUNT(r.id) as respondent_count,
            AVG(c.sttb_index) as avg_sttb,
            AVG(c.ps1_transparency) as avg_p1,
            AVG(c.ps2_ethics) as avg_p2,
            AVG(c.ps3_privacy) as avg_p3,
            AVG(c.ps4_security) as avg_p4,
            AVG(c.ps5_inclusion) as avg_p5
        FROM respondents r
        JOIN computed_scores c ON r.id = c.respondent_id
    """
    params = []
    
    if filters:
        conditions = []
        if filters.get("division") and filters["division"] != "All":
            conditions.append("r.district = ?")
            params.append(filters["division"])
        if filters.get("age_group") and filters["age_group"] != "All":
            conditions.append("r.age_group = ?")
            params.append(filters["age_group"])
        if filters.get("gender") and filters["gender"] != "All":
            conditions.append("r.gender = ?")
            params.append(filters["gender"])
        if filters.get("occupation") and filters["occupation"] != "All":
            conditions.append("r.occupation = ?")
            params.append(filters["occupation"])
            
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
            
    query += " GROUP BY r.district"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    stats_by_district = {}
    for row in rows:
        stats_by_district[row["district"]] = {
            "count": row["respondent_count"],
            "sttb_index": round(row["avg_sttb"], 2) if row["avg_sttb"] is not None else None,
            "transparency": round(row["avg_p1"], 2) if row["avg_p1"] is not None else None,
            "ethics": round(row["avg_p2"], 2) if row["avg_p2"] is not None else None,
            "privacy": round(row["avg_p3"], 2) if row["avg_p3"] is not None else None,
            "security": round(row["avg_p4"], 2) if row["avg_p4"] is not None else None,
            "inclusion": round(row["avg_p5"], 2) if row["avg_p5"] is not None else None,
        }
        
    # Build complete geospatial structure for all 12 divisions
    divisions_payload = {}
    total_respondents = 0
    all_scores = []
    
    for div_name, coords in SARAWAK_DIVISIONS.items():
        div_stat = stats_by_district.get(div_name, {
            "count": 0,
            "sttb_index": None,
            "transparency": None,
            "ethics": None,
            "privacy": None,
            "security": None,
            "inclusion": None
        })
        
        count = div_stat["count"]
        total_respondents += count
        index_val = div_stat["sttb_index"]
        
        if count > 0 and index_val is not None:
            all_scores.append(index_val)
            eval_info = survey.get_trust_level(index_val)
            trust_level = eval_info["level"]
            trust_color = eval_info["color"]
            interpretation = eval_info["interpretation"]
        else:
            trust_level = "No Data"
            trust_color = "#7f8c8d"  # Neutral Gray
            interpretation = "No survey submissions recorded for this division yet."
            
        divisions_payload[div_name] = {
            "division": div_name,
            "coordinates": coords,
            "respondent_count": count,
            "sttb_index": index_val,
            "trust_level": trust_level,
            "color": trust_color,
            "interpretation": interpretation,
            "pillar_scores": {
                "transparency": div_stat["transparency"],
                "ethics": div_stat["ethics"],
                "privacy": div_stat["privacy"],
                "security": div_stat["security"],
                "inclusion": div_stat["inclusion"]
            }
        }
        
    overall_mean = round(float(np.mean(all_scores)), 2) if all_scores else None
    
    return {
        "status": "success",
        "api_name": "STTB Map Visualisation API",
        "version": "1.0",
        "timestamp": datetime.now().isoformat(),
        "total_divisions": len(SARAWAK_DIVISIONS),
        "total_respondents": total_respondents,
        "statewide_average_sttb": overall_mean,
        "divisions": divisions_payload
    }


# -----------------------------------------------------------------------------
# 2. GEOJSON API: District Polygon & Point Feature Collection
# -----------------------------------------------------------------------------
def get_sarawak_geojson():
    """
    Generates standard GeoJSON FeatureCollection for Sarawak divisions,
    integrating real-time trust metrics into feature properties.
    Fulfills Component 1 of Section 3.4.4.
    """
    map_data = get_district_map_data()
    features = []
    
    for div_name, info in map_data["divisions"].items():
        feature = {
            "type": "Feature",
            "properties": {
                "name": div_name,
                "respondent_count": info["respondent_count"],
                "sttb_index": info["sttb_index"],
                "trust_level": info["trust_level"],
                "marker_color": info["color"],
                "pillars": info["pillar_scores"]
            },
            "geometry": {
                "type": "Point",
                "coordinates": [info["coordinates"]["lon"], info["coordinates"]["lat"]]
            }
        }
        features.append(feature)
        
    return {
        "type": "FeatureCollection",
        "metadata": {
            "title": "Sarawak Administrative Divisions STTB Trust Map",
            "source": "Sarawak Tech-Trust Barometer Research Engine",
            "generated_at": datetime.now().isoformat()
        },
        "features": features
    }


# -----------------------------------------------------------------------------
# 3. DASHBOARD METRICS API
# -----------------------------------------------------------------------------
def get_dashboard_summary():
    """
    Returns overall state-level aggregate scores, pillar breakdown, and respondent volume.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM respondents")
    total_resp = cursor.fetchone()[0]
    
    cursor.execute("""
        SELECT 
            AVG(sttb_index) as avg_index,
            AVG(ps1_transparency) as avg_p1,
            AVG(ps2_ethics) as avg_p2,
            AVG(ps3_privacy) as avg_p3,
            AVG(ps4_security) as avg_p4,
            AVG(ps5_inclusion) as avg_p5
        FROM computed_scores
    """)
    row = cursor.fetchone()
    conn.close()
    
    if total_resp == 0 or row["avg_index"] is None:
        return {
            "status": "empty",
            "total_respondents": 0,
            "sttb_index": 0.0,
            "trust_evaluation": survey.get_trust_level(0.0),
            "pillar_averages": {"P1": 0.0, "P2": 0.0, "P3": 0.0, "P4": 0.0, "P5": 0.0}
        }
        
    avg_index = round(float(row["avg_index"]), 2)
    evaluation = survey.get_trust_level(avg_index)
    
    return {
        "status": "success",
        "total_respondents": total_resp,
        "sttb_index": avg_index,
        "trust_evaluation": evaluation,
        "pillar_averages": {
            "P1": round(float(row["avg_p1"]), 2),
            "P2": round(float(row["avg_p2"]), 2),
            "P3": round(float(row["avg_p3"]), 2),
            "P4": round(float(row["avg_p4"]), 2),
            "P5": round(float(row["avg_p5"]), 2)
        }
    }


# -----------------------------------------------------------------------------
# 4. OPTIONAL STANDALONE HTTP REST API SERVER
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    from http.server import HTTPServer, BaseHTTPRequestHandler
    from urllib.parse import urlparse, parse_qs

    class STTBAPIHandler(BaseHTTPRequestHandler):
        def _send_json(self, data, status=200):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(data, indent=2).encode("utf-8"))

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if path in ["/api/map/districts", "/api/map"]:
                filters = {k: v[0] for k, v in query.items()}
                data = get_district_map_data(filters=filters)
                self._send_json(data)
            elif path == "/api/map/geojson":
                data = get_sarawak_geojson()
                self._send_json(data)
            elif path in ["/api/dashboard/stats", "/api/dashboard"]:
                data = get_dashboard_summary()
                self._send_json(data)
            elif path == "/api/health":
                self._send_json({"status": "healthy", "service": "STTB Back-End API"})
            else:
                self._send_json({"error": "Endpoint not found", "available_endpoints": [
                    "/api/map/districts", "/api/map/geojson", "/api/dashboard/stats", "/api/health"
                ]}, status=404)

        def log_message(self, format, *args):
            # Clean quiet server log
            sys.stderr.write(f"[STTB API Server] {self.address_string()} - {format % args}\n")

    port = 8000
    server = HTTPServer(("0.0.0.0", port), STTBAPIHandler)
    print(f"============================================================")
    print(f"STTB BACK-END API SERVER RUNNING ON http://localhost:{port}")
    print(f"============================================================")
    print(f"Map API Endpoint:       http://localhost:{port}/api/map/districts")
    print(f"GeoJSON API Endpoint:   http://localhost:{port}/api/map/geojson")
    print(f"Dashboard API Endpoint: http://localhost:{port}/api/dashboard/stats")
    print(f"Health Check:           http://localhost:{port}/api/health")
    print(f"Press Ctrl+C to terminate.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down STTB Back-End API server.")
