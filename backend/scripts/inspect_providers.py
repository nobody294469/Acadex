import os
import httpx
import json
from dotenv import load_dotenv

load_dotenv('.env')

gemini_key = os.getenv('GEMINI_API_KEY')
groq_key = os.getenv('GROQ_API_KEY')
openrouter_key = os.getenv('OPENROUTER_API_KEY')

print(f"Gemini key present: {bool(gemini_key)}")
print(f"Groq key present: {bool(groq_key)}")
print(f"OpenRouter key present: {bool(openrouter_key)}")

# 1. Groq models
try:
    r = httpx.get('https://api.groq.com/openai/v1/models', headers={'Authorization': f'Bearer {groq_key}'}, timeout=10)
    print(f"Groq status: {r.status_code}")
    if r.status_code == 200:
        models = [m['id'] for m in r.json().get('data', [])]
        print(f"Groq total models: {len(models)}")
        oss_models = [m for m in models if any(k in m.lower() for k in ['oss', 'gpt', '120b', '20b'])]
        print(f"Groq OSS/GPT models: {oss_models}")
        llama_models = [m for m in models if 'llama' in m.lower()]
        print(f"Groq Llama models: {llama_models}")
        all_active = [m['id'] for m in r.json().get('data', []) if m.get('active', True)]
        print(f"Groq all models sample: {models[:10]}")
except Exception as e:
    print(f"Groq error: {e}")

# 2. Gemini models
try:
    r = httpx.get(f'https://generativelanguage.googleapis.com/v1beta/models?key={gemini_key}', timeout=10)
    print(f"Gemini status: {r.status_code}")
    if r.status_code == 200:
        models = r.json().get('models', [])
        all_names = [m['name'].replace('models/', '') for m in models]
        flash_models = [m for m in all_names if 'flash' in m.lower()]
        print(f"Gemini flash models: {flash_models}")
        all_gemini = [m for m in all_names if 'gemini' in m.lower()]
        print(f"Gemini all models: {all_gemini}")
except Exception as e:
    print(f"Gemini error: {e}")

# 3. OpenRouter auth and free models
try:
    r = httpx.get('https://openrouter.ai/api/v1/auth/key', headers={'Authorization': f'Bearer {openrouter_key}'}, timeout=10)
    print(f"OpenRouter auth status: {r.status_code}")
    if r.status_code == 200:
        data = r.json().get('data', {})
        label = data.get('label')
        limit = data.get('limit')
        usage = data.get('usage')
        is_free_tier = data.get('is_free_tier')
        rate_limit = data.get('rate_limit')
        print(f"OpenRouter key info: label={label}, limit={limit}, usage={usage}, is_free_tier={is_free_tier}, rate_limit={rate_limit}")
    
    r_models = httpx.get('https://openrouter.ai/api/v1/models', timeout=10)
    if r_models.status_code == 200:
        all_m = r_models.json().get('data', [])
        free_models = [
            m['id'] for m in all_m 
            if m.get('pricing', {}).get('prompt') in ['0', 0, '0.0'] 
            and m.get('pricing', {}).get('completion') in ['0', 0, '0.0']
        ]
        print(f"OpenRouter free models count: {len(free_models)}")
        free_with_pricing = [
            (m['id'], m.get('context_length'), m.get('pricing')) 
            for m in all_m if m['id'] in free_models
        ]
        print("Free models sample:")
        for item in free_with_pricing[:15]:
            print(f"  {item[0]} (context: {item[1]})")
except Exception as e:
    print(f"OpenRouter error: {e}")

# Print detailed Gemini model metadata for candidate models
print("\n--- Detailed Gemini Candidate Models ---")
if gemini_key:
    for m_id in ['gemini-3.8-flash', 'gemini-3.5-flash-lite', 'gemini-2.5-flash']:
        try:
            r = httpx.get(f'https://generativelanguage.googleapis.com/v1beta/models/{m_id}?key={gemini_key}', timeout=10)
            if r.status_code == 200:
                data = r.json()
                print(f"Model: {data.get('name')} | Display: {data.get('displayName')} | Supported methods: {data.get('supportedGenerationMethods')} | Input limit: {data.get('inputTokenLimit')} | Output limit: {data.get('outputTokenLimit')}")
            else:
                print(f"Model {m_id} error: {r.status_code}")
        except Exception as e:
            print(f"Model {m_id} exception: {e}")

print("\n--- All 13 OpenRouter Free Models ---")
try:
    r_models = httpx.get('https://openrouter.ai/api/v1/models', timeout=10)
    if r_models.status_code == 200:
        all_m = r_models.json().get('data', [])
        free_m = [m for m in all_m if m.get('pricing', {}).get('prompt') in ['0', 0, '0.0'] and m.get('pricing', {}).get('completion') in ['0', 0, '0.0']]
        for m in free_m:
            print(f"ID: {m['id']}")
            print(f"  Name: {m.get('name')}")
            print(f"  Context: {m.get('context_length')}")
            print(f"  Architecture: {m.get('architecture')}")
            print(f"  Top Provider: {m.get('top_provider')}")
            print(f"  Pricing: {m.get('pricing')}")
except Exception as e:
    print(f"OpenRouter free models exception: {e}")
