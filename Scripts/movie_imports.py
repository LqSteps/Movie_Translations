#!/usr/bin/env python3
"""
TMDB Traduções - MODE: TOP POPULARITY (Discovery)
Recursos:
- Busca os Top 500 Filmes e Top 500 Séries atuais.
- Ignora automaticamente: Reality Shows, Jornais, Talk Shows.
- Verifica se a pasta já existe antes de processar.
- Baixa Séries completas (Todas as Temporadas/Episódios).
"""

import os
import requests
import json
import time
import csv
import re

# --- CONFIGURAÇÕES ---
TMDB_API_KEY = "20c117664b56c63145516208a9dd5f5f"
TMDB_BASE_URL = "https://api.themoviedb.org/3"
OUTPUT_DIR = "/GitHub/Repos/Movie_Translations/Traduções"

# Quantas páginas baixar? (20 itens por página)
# 25 páginas = 500 itens de cada tipo
PAGES_TO_FETCH = 25 

# IDs de gêneros para EXCLUIR em Séries (News, Reality, Talk)
IGNORED_GENRES = "10763,10764,10767"

os.makedirs(OUTPUT_DIR, exist_ok=True)

print("=" * 60)
print("🏆 TMDB Traduções - TOP 500 POPULARITY")
print("=" * 60)

# --- CACHE LOCAL ---

def get_existing_projects():
    """Mapeia pastas existentes para pular processamento"""
    if not os.path.exists(OUTPUT_DIR): return set()
    existing = set()
    print("📂 Indexando biblioteca local...")
    for root, dirs, files in os.walk(OUTPUT_DIR):
        for d in dirs:
            # Normaliza: "Breaking Bad (2008)" -> "breakingbad2008"
            # Normaliza: "[SERIE] Breaking Bad" -> "breakingbad"
            clean = re.sub(r'\[serie\]', '', d, flags=re.IGNORECASE)
            clean = re.sub(r'[^a-z0-9]', '', clean.lower())
            existing.add(clean)
            
            # Adiciona versão sem ano também (pra garantir)
            match = re.match(r'^(.*)(\d{4})$', clean)
            if match: existing.add(match.group(1))
            
    print(f"✅ {len(existing)} itens locais indexados.\n")
    return existing

# --- API DISCOVERY ---

def fetch_popular_items(media_type, total_pages):
    """Baixa lista de populares do TMDB"""
    all_results = []
    print(f"📡 Baixando Top {total_pages * 20} {media_type.upper()} do TMDB...")
    
    for page in range(1, total_pages + 1):
        try:
            url = f"{TMDB_BASE_URL}/discover/{media_type}"
            params = {
                "api_key": TMDB_API_KEY,
                "language": "en-US",
                "sort_by": "popularity.desc",
                "include_adult": "false",
                "include_video": "false",
                "page": page
            }
            
            # Filtro de gêneros para TV
            if media_type == 'tv':
                params["without_genres"] = IGNORED_GENRES
                
            r = requests.get(url, params=params)
            data = r.json()
            
            if "results" in data:
                for item in data["results"]:
                    item['media_type'] = media_type # Garante que o tipo tá marcado
                    all_results.append(item)
            
            print(f"   📄 Página {page}/{total_pages} ok", end="\r")
            time.sleep(0.1) # Evita rate limit
            
        except Exception as e:
            print(f"   ❌ Erro na página {page}: {e}")
            
    print(f"\n✅ {len(all_results)} itens encontrados.\n")
    return all_results

# --- FUNÇÕES DE DETALHES E SALVAMENTO ---

def get_tv_seasons(tid):
    try: 
        r = requests.get(f"{TMDB_BASE_URL}/tv/{tid}", params={"api_key": TMDB_API_KEY}).json()
        return [s["season_number"] for s in r.get("seasons",[]) if s["season_number"] > 0]
    except: return []

def get_season_episodes(tid, sn):
    try: 
        r = requests.get(f"{TMDB_BASE_URL}/tv/{tid}/season/{sn}", params={"api_key": TMDB_API_KEY}).json()
        return [e["episode_number"] for e in r.get("episodes",[])]
    except: return []

def obter_traducoes(cid, ctype, s=None, e=None):
    url = f"{TMDB_BASE_URL}/{ctype}/{cid}" + (f"/season/{s}" if s else "") + (f"/episode/{e}" if e else "") + "/translations"
    try: return requests.get(url, params={"api_key": TMDB_API_KEY}).json().get("translations", [])
    except: return []

def obter_detalhes(cid, ctype, s=None, e=None):
    url = f"{TMDB_BASE_URL}/{ctype}/{cid}" + (f"/season/{s}" if s else "") + (f"/episode/{e}" if e else "")
    try:
        d = requests.get(url, params={"api_key": TMDB_API_KEY, "language": "en-US"}).json()
        res = {"id": d.get("id"), "overview": d.get("overview","")}
        if "title" in d: res["title"] = d["title"]
        if "name" in d: res["name"] = d["name"]
        return res
    except: return {}

def obter_creditos(cid, ctype):
    try:
        d = requests.get(f"{TMDB_BASE_URL}/{ctype}/{cid}/credits", params={"api_key": TMDB_API_KEY}).json()
        return {"cast": [{"id":p["id"],"name":p["name"],"character":p.get("character")} for p in d.get("cast",[])[:10]],
                "directors": [{"id":p["id"],"name":p["name"]} for p in d.get("crew",[]) if p["job"]=="Director"]}
    except: return {"cast":[], "directors":[]}

def get_output_dir(c, s=None, e=None):
    title = c.get("title", c.get("name", "Unknown"))
    safe = "".join(x for x in title if x.isalnum() or x in " -_").strip()
    
    # Data de lançamento para pasta
    date = c.get("release_date", c.get("first_air_date", ""))
    year = date[:4] if date and len(date) >= 4 else ""
    
    if c["media_type"] == "tv":
        base = os.path.join(OUTPUT_DIR, f"[SERIE] {safe}")
        if s: base = os.path.join(base, f"Season {s}")
        if e: base = os.path.join(base, "Episodes")
        return base
    
    # Filme
    folder_name = f"{safe} ({year})" if year else safe
    return os.path.join(OUTPUT_DIR, folder_name)

def check_file_exists(path, filename):
    return os.path.exists(os.path.join(path, filename))

def save(path, filename, trads, dets, creds):
    os.makedirs(path, exist_ok=True)
    
    # Salva JSON Traduções
    with open(os.path.join(path, f"{filename}_translations.json"), "w", encoding="utf-8") as f: 
        json.dump(trads, f, indent=4, ensure_ascii=False)
    
    # Salva CSV
    if trads:
        with open(os.path.join(path, f"{filename}_translations.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=trads[0].keys())
            w.writeheader()
            w.writerows(trads)
            
    # Salva Info
    with open(os.path.join(path, f"{filename}_info.json"), "w", encoding="utf-8") as f: 
        json.dump({**dets, **creds}, f, indent=4, ensure_ascii=False)

# --- PROCESSAMENTO ---

def process_tv_season(c, s):
    print(f"      📺 Season {s}...")
    path = get_output_dir(c, s)
    
    # Se já tem info da season, não baixa traduções dela dnv, mas checa episódios
    if not check_file_exists(path, "Season_info.json"):
        trads = obter_traducoes(c["id"], "tv", s)
        dados = [{"iso": t.get("iso_639_1"), "name": t["data"].get("name"), "overview": t["data"].get("overview")} for t in trads]
        save(path, "Season", dados, obter_detalhes(c["id"], "tv", s), {})
    
    eps = get_season_episodes(c["id"], s)
    new_eps = 0
    for e in eps:
        ep_path = get_output_dir(c, s, e)
        if not check_file_exists(ep_path, f"E{e:02d}_info.json"):
            trads = obter_traducoes(c["id"], "tv", s, e)
            if trads:
                dados = [{"iso": t.get("iso_639_1"), "name": t["data"].get("name"), "overview": t["data"].get("overview")} for t in trads]
                save(ep_path, f"E{e:02d}", dados, obter_detalhes(c["id"], "tv", s, e), {})
                new_eps += 1
    if new_eps > 0: print(f"        ✓ {new_eps} episódios salvos")

def process_item(item, existing_cache):
    title = item.get("title", item.get("name"))
    date = item.get("release_date", item.get("first_air_date", ""))
    year = date[:4] if date and len(date)>=4 else ""
    
    # Normalização para checagem rápida no cache
    clean_title = re.sub(r'[^a-z0-9]', '', title.lower())
    
    # Verifica se já existe na pasta
    check_key = f"{clean_title}{year}"
    if check_key in existing_cache or clean_title in existing_cache:
        return "skipped" # Pula silenciosamente ou com log mínimo

    print(f"⚡ Novo Item: {title} ({year}) [{item['media_type'].upper()}]")
    
    if item["media_type"] == "tv":
        # Garante criação da pasta raiz da série
        base_path = get_output_dir(item)
        if not os.path.exists(base_path): os.makedirs(base_path)
        
        seasons = get_tv_seasons(item["id"])
        if not seasons: print("      ⚠️ Nenhuma temporada encontrada.")
        for s in seasons:
            process_tv_season(item, s)
    else:
        # Processa Filme
        path = get_output_dir(item)
        filename = f"{re.sub(r'[^a-zA-Z0-9]', '', title)}_{year}"
        
        trads = obter_traducoes(item["id"], "movie")
        dados = [{"iso": t.get("iso_639_1"), "title": t["data"].get("title"), "overview": t["data"].get("overview")} for t in trads]
        save(path, filename, dados, obter_detalhes(item["id"], "movie"), obter_creditos(item["id"], "movie"))
        print(f"      💾 Filme Salvo")
        
    return "processed"

def main():
    # 1. Mapeia o que já temos
    existing = get_existing_projects()
    
    # 2. Baixa os Top Filmes
    movies = fetch_popular_items('movie', PAGES_TO_FETCH)
    
    # 3. Baixa as Top Séries
    tvs = fetch_popular_items('tv', PAGES_TO_FETCH)
    
    # 4. Combina e processa
    all_items = movies + tvs
    # Ordena por popularidade geral (misturando filmes e séries)
    all_items.sort(key=lambda x: x.get("popularity", 0), reverse=True)
    
    print(f"🚀 Iniciando processamento de {len(all_items)} itens...\n")
    
    processed_count = 0
    skipped_count = 0
    
    for item in all_items:
        try:
            status = process_item(item, existing)
            if status == "processed":
                processed_count += 1
                # Pequena pausa apenas quando baixar dados reais para não spammar a API
                time.sleep(0.2) 
            else:
                skipped_count += 1
        except KeyboardInterrupt:
            print("\n🛑 Interrompido pelo usuário.")
            break
        except Exception as e:
            print(f"❌ Erro ao processar {item.get('title', 'item')}: {e}")

    print("=" * 60)
    print(f"✅ FINALIZADO!")
    print(f"📥 Novos Baixados: {processed_count}")
    print(f"⏭️  Já Existentes (Pulados): {skipped_count}")
    print("=" * 60)

if __name__ == "__main__":
    main()
