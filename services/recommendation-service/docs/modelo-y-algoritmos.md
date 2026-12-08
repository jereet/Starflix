# Modelo Híbrido, Decisiones Algorítmicas y Post-Ranking

Documentación de las decisiones de modelado, análisis del dataset semilla, alternativas descartadas y formulación matemática exacta del motor de `recommendation-service`.

---

## 1. Radiografía empírica del dataset y motivación del enfoque híbrido

Al inspeccionar la distribución real de interacciones válidas (`1..5`) sobre el catálogo de **Starflix** (~19.151 películas únicas post-deduplicación y ~59.500 valoraciones curadas):

- **Densidad alta por usuario:** los `2.000` usuarios válidos (`usr_0001`–`usr_2000`) poseen entre **10 y 78 reseñas** cada uno (mediana: **24 reseñas**, media: ~30).
- **Distribución *long-tail* pronunciada por película:**
  - **~35 % del catálogo (~6.700 películas)** tiene **0 reseñas** en `reviews`.
  - **~37,5 % (~7.177 películas)** tiene apenas **1 o 2 reseñas**.
  - **~16 % (3.087 películas)** acumula **≥ 5 reseñas**, y **977 películas (~5 %)** concentran **≥ 20 reseñas** (núcleo colaborativo denso).
  - En contraste, casi el **100 % del catálogo** cuenta con metadatos ricos (`title`, `genres`, `directors`, `cast`, `writers`, `year`, `plot`/`fullplot` e `imdb.{rating, votes}`).

**Consecuencia directa de diseño:** un filtrado colaborativo puro ignora más del 70 % del catálogo por falta de votos (*item cold-start*), mientras que un filtrado basado únicamente en contenido desaprovecha las ~59.500 calificaciones y tiende a sobre-especializar temáticamente (*filter bubble*). Por ello se diseñó un **ensamble híbrido adaptativo** que pondera dinámicamente colaboración, contenido y calidad Bayesiana según el soporte de cada película candidata.

---

## 2. Alternativas evaluadas y criterios de descarte

1. **LLMs generativos en tiempo de consulta (en la nube o locales):**
   - *Motivo de descarte:* resulta inviable inyectar ~19.151 películas en la ventana de contexto de un prompt por solicitud HTTP, además de incumplir por órdenes de magnitud la restricción de latencia `< 100 ms` (el diálogo conversacional cinéfilo corresponde a `ai-service`).
2. **Embeddings semánticos densos en CPU (`ONNX` / `fastembed`):**
   - *Motivo de descarte en el alcance base:* aunque son ejecutables sin GPU en pocos minutos, requieren empaquetar o descargar pesos externos durante `docker compose up` y aumentan el tiempo de arranque en frío y el tamaño de imagen, mientras que **TF-IDF sobre *Metadata Soup* estructurado + LSA (`TruncatedSVD`)** corre 100 % offline en pocos segundos con alta precisión temática.
3. **`scikit-surprise` (FunkSVD compilado en Cython):**
   - *Motivo de descarte:* presenta incompatibilidad con `numpy >= 2` y exige instalar toolchain de compilación C (`gcc`/`python3-dev`) en la imagen Docker, agregando dependencias redundantes cuando `SciPy` y `scikit-learn` proveen descomposición SVD dispersa optimizada en ruedas binarias oficiales.
4. **Redes Neuronales (*Neural Collaborative Filtering* / MLP / Two-Tower):**
   - *Motivo de descarte:* con ~59.500 interacciones sobre ~19.151 ítems (~3 votos promedio por película), las arquitecturas neuronales sobre IDs tienden a memorizar el 5 % de películas populares y sobreajustar en la cola larga, además de inflar innecesariamente la imagen Docker con PyTorch CPU.
5. **User-KNN vs. Item-KNN:**
   - *Decisión:* para afinidad `usuario → película` se prefirió **Biased SVD** sobre User-KNN porque la intersección exacta de películas votadas por dos usuarios con ~24 votos es baja y SVD captura **afinidad transitiva** en el espacio latente (`48d`). En cambio, para `película → películas similares` **sí se incorporó Item-Item Shrunk Cosine KNN** junto con SVD y LSA, aprovechando co-calificaciones directas en el núcleo denso con costo `< 2 s` en álgebra dispersa.

---

## 3. Formulación matemática del motor implementado

### 3.1 Capa A — Baseline Bayesiano Unificado (`strategy: "popular"`)

Combina la señal interna curada de la comunidad Starflix ($v_i$ votos en `1..5`, media $R_i$, media global $C_{\text{int}}$, umbral $m_{\text{int}} = \max(5, P_{75}(v))$) con la señal externa curada de IMDb (reescalada afínmente de `[1, 10]` a `[1, 5]` mediante $R_i^{\text{imdb}} = 1 + 4\frac{\text{clip}(r, 1, 10) - 1}{9}$, votos $v_i^{\text{imdb}}$, media $C_{\text{imdb}}$ y umbral $m_{\text{imdb}} = \max(500, P_{75}(v^{\text{imdb}}))$):

$$WR_i^{\text{int}} = \frac{v_i}{v_i + m_{\text{int}}}R_i + \frac{m_{\text{int}}}{v_i + m_{\text{int}}}C_{\text{int}}, \qquad WR_i^{\text{imdb}} = \frac{v_i^{\text{imdb}}}{v_i^{\text{imdb}} + m_{\text{imdb}}}R_i^{\text{imdb}} + \frac{m_{\text{imdb}}}{v_i^{\text{imdb}} + m_{\text{imdb}}}C_{\text{imdb}}$$

$$WR_i = 0.55\,WR_i^{\text{int}} + 0.45\,WR_i^{\text{imdb}}$$

Cuando una película carece de dato válido en IMDb, se asigna $v_i^{\text{imdb}} = 0 \implies WR_i^{\text{imdb}} = C_{\text{imdb}}$, manteniendo a todo el catálogo exactamente en la misma escala sin premiar ni castigar valores faltantes. La versión reescalada min-max $\widetilde{WR}_i \in [0, 1]$ actúa además como regularizador suave de calidad en el resto de las estrategias.

### 3.2 Capa B — Contenido TF-IDF sobre *Metadata Soup* + LSA (`128d`) + Texto de Reseñas

1. **Documento sintético estructurado por película:** concatena tokens prefijados con repetición intencional para evitar colisiones léxicas entre nombres propios y dar peso semántico a créditos y época:
   - `genre_<slug>` (`×3`), `dir_<slug>` (`×3`, hasta 3 directores), `cast_<slug>` (`×2`, top-5 reparto), `writer_<slug>` (`×1`, hasta 3 guionistas) y `decade_<YYYY>s` (`×2`), seguidos de `title`, `plot` y `fullplot`.
2. **Vectorización y reducción latente (LSA):** `TfidfVectorizer(max_features=25000, ngram_range=(1, 2), sublinear_tf=True, stop_words="english")` proyectado con `TruncatedSVD(n_components=128, random_state=42)` y normalización L2 por fila → $V^{\text{LSA}} \in \mathbb{R}^{N \times 128}$.
3. **Perfil de contenido del usuario enriquecido con sus reseñas:**
   - Para evitar que un usuario que solo emitió calificaciones altas iguales (p. ej. todas `5★`) anule su vector al centrar únicamente respecto de $\bar{r}_u$, se utiliza un peso híbrido anclado en el punto neutro `3.0` y ajustado por exigencia personal:
     $$w_{ui} = (r_{ui} - 3.0) + 0.5\,(r_{ui} - \bar{r}_u)$$
   - Adicionalmente, los comentarios textuales (`comment` con `≥ 12` caracteres) de las reseñas positivas (`rating >= 4`) escritas por el usuario se transforman por el mismo pipeline `TF-IDF → LSA` para obtener $c_u^{\text{LSA}}$, integrándose al perfil:
     $$p_u^{\text{cont}} = \operatorname{norm}_{L2}\!\left(\operatorname{norm}_{L2}\!\left(\sum_{i \in I_u} w_{ui}\,V_i^{\text{LSA}}\right) + 0.15\,c_u^{\text{LSA}}\right)$$

### 3.3 Capa C — Filtrado Colaborativo: Biased SVD (`48d`) + Item-Item Shrunk Cosine KNN

1. **Biased SVD sobre residuos dispersos (`CSR`):**
   - Estimación analítica regularizada ($\lambda_i = 10$, $\lambda_u = 5$):
     $$\mu = \bar{r}, \qquad b_i = \frac{\sum_{u \in U_i}(r_{ui} - \mu)}{|U_i| + \lambda_i}, \qquad b_u = \frac{\sum_{i \in I_u}(r_{ui} - \mu - b_i)}{|I_u| + \lambda_u}$$
   - Se factoriza la matriz dispersa de residuos $e_{ui} = r_{ui} - (\mu + b_u + b_i)$ mediante `TruncatedSVD(n_components=48, random_state=42)` obteniendo factores $P_u$ y $Q_i$, con predicción colaborativa normalizada:
     $$\hat{r}_{ui} = \mu + b_u + b_i + P_u^\top Q_i, \qquad \widetilde{S}_{\text{colab}}(u, i) = \frac{\operatorname{clip}(\hat{r}_{ui}, 1, 5) - 1}{4} \in [0, 1]$$
2. **Item-Item Shrunk Cosine KNN:**
   - Sobre la matriz dispersa centrada y normalizada por columna $\hat{R}_c$, se computa el producto disperso $\hat{R}_c^\top \hat{R}_c$ amortiguado por el conteo de co-valoraciones $n_{ij}$ ($\lambda_{\text{knn}} = 5$):
     $$S_{ij}^{\text{knn}} = \max\!\left(0,\; \frac{n_{ij}}{n_{ij} + 5}\,\cos(\hat{R}_{\cdot i}^c, \hat{R}_{\cdot j}^c)\right)$$

### 3.4 Ensamble Adaptativo por Endpoint

- **Recomendaciones personalizadas (`GET /internal/recommendations?userId=usr_XXXX`):**
  Para usuarios con `≥ 3` valoraciones válidas, se excluyen todas las películas ya calificadas y se calcula:
  $$\text{Score}(u, i) = \alpha(v_i)\,\widetilde{S}_{\text{colab}}(u, i) + \big(1 - \alpha(v_i)\big)\,\widetilde{S}_{\text{cont}}(u, i) + 0.15\,\widetilde{WR}_i, \qquad \alpha(v_i) = 0.65\frac{v_i}{v_i + 5}$$
  Así, en películas con amplio respaldo de votos ($v_i \gg 5$) predomina la predicción colaborativa SVD, mientras que en la cola larga ($v_i \to 0$) la ponderación migra suavemente hacia afinidad de contenido + baseline.

- **Películas similares (`GET /internal/movies/{id}/similar`):**
  Excluye siempre la película consultada y combina similitud temática en LSA con co-calificación amortiguada (60 % Item-KNN directo + 40 % coseno latente SVD):
  $$\text{Sim}(i, j) = (1 - \beta_{ij})\max(0, \cos(V_i^{\text{LSA}}, V_j^{\text{LSA}})) + \beta_{ij}\,S_{ij}^{\text{colab}} + 0.08\,\widetilde{WR}_j, \qquad \beta_{ij} = 0.45\frac{\min(v_i, v_j)}{\min(v_i, v_j) + 3}$$
  Si una película careciera por completo de texto y votos, activa un respaldo determinista por índice de Jaccard sobre `genres` + $0.08\,\widetilde{WR}_j$.

---

## 4. Heurísticas Post-Ranking de Diversidad y MMR (`post_ranking.py`)

Sobre el pool de candidatos mejor puntuados (Top-60 por usuario, Top-40 por película similar y Top-150 del ranking popular) se aplica una selección *greedy* que evita listas monótonas:

1. **Maximal Marginal Relevance (MMR) liviano ($\lambda = 0.85$):**
   $$\text{MMR}(c) = \lambda\,\widetilde{\text{Rel}}(c) - (1 - \lambda)\,\max_{s \in S}\cos(V_c^{\text{LSA}}, V_s^{\text{LSA}})$$
   penalizando candidatos casi idénticos en el espacio latente a otros ya incluidos en el riel.
2. **Topes suaves por creador y franquicia:**
   - Máximo **`2` películas del mismo director principal** (`max_per_director = 2`).
   - Máximo **`2` películas con la misma clave normalizada de saga/franquicia** (`max_per_franchise = 2`, agrupando secuelas numeradas, números romanos y subtítulos tras `:`, `-`, `Part`, `Vol.`, `Episode`).
   - Si en un pool pequeño todos los candidatos restantes alcanzaran un tope antes de completar `K`, la restricción se relaja automáticamente para no devolver menos elementos de los disponibles.

---

## 5. Referencias

- Ver [arquitectura.md](arquitectura.md) para detalles sobre el almacenamiento en memoria de las tablas resultantes.
- Ver [ciclo-de-vida-y-persistencia.md](ciclo-de-vida-y-persistencia.md) para detalles sobre tiempos de construcción y persistencia en disco.
