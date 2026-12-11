# -*- coding: utf-8 -*-
"""
Descrição das ferramentas expostas via MCP (nome, descrição, JSON Schema).

Sem dependências do QGIS: é importado tanto pelo plugin quanto pela ponte
mcp_server.py. Cada nome aqui precisa existir em executor.ACTIONS ou em
actions/inspection.TOOLS (há um teste para isso).
"""


def _obj(props=None, required=()):
    return {"type": "object", "properties": props or {}, "required": list(required)}


_S = {"type": "string"}
_N = {"type": "number"}
_I = {"type": "integer"}
_B = {"type": "boolean"}


def _s(desc):
    return {"type": "string", "description": desc}


_LAYER = _s("Nome exato da camada no projeto (diferencia maiúsculas/minúsculas)")
_OUT = _s("Nome da camada de saída que será adicionada ao projeto")

TOOLS = {
    # ------------------------------------------------------------ inspeção
    "ping": ("Testa a conexão com o QGIS. Devolve {\"pong\": true}.", _obj()),
    "get_project_info": (
        "Resumo do projeto: título, arquivo, CRS, camadas (nome e tipo) e extensão do mapa.",
        _obj()),
    "get_layer_info": (
        "Detalhes de uma camada: CRS, tipo de geometria, campos (nome/tipo), nº de feições, "
        "extensão, filtro, seleção. Use ANTES de montar expressões ou filtros.",
        _obj({"layer_name": _LAYER}, ["layer_name"])),
    "get_features": (
        "Amostra de feições com atributos (máx. 500). Aceita filtro por expressão QGIS.",
        _obj({
            "layer_name": _LAYER,
            "limit": {"type": "integer", "description": "Máximo de feições (padrão 20)"},
            "expression": _s("Expressão QGIS para filtrar, ex.: \"area\" > 100"),
            "fields": {"type": "array", "items": _S, "description": "Campos a devolver (padrão: todos)"},
            "include_geometry": {"type": "boolean", "description": "Inclui a geometria em WKT"},
        }, ["layer_name"])),
    "get_algorithm_help": (
        "Parâmetros e saídas de um algoritmo do Processing, com os nomes exatos para run_algorithm.",
        _obj({"algorithm_id": _s("Ex.: native:extractbyattribute")}, ["algorithm_id"])),
    "render_map": (
        "Renderiza o mapa atual como imagem PNG para você ver o resultado.",
        _obj({"width": {"type": "integer", "description": "Largura em px (100-4000, padrão 1200)"},
              "height": {"type": "integer", "description": "Altura em px (100-4000, padrão 800)"}})),
    "set_layer_visibility": (
        "Liga ou desliga a visibilidade de uma camada.",
        _obj({"layer_name": _LAYER, "visible": _B}, ["layer_name"])),
    "save_project": (
        "Salva o projeto. Informe 'path' se ele ainda não tem arquivo. [grava arquivo]",
        _obj({"path": _s("Caminho do .qgz/.qgs (opcional)")})),

    # ------------------------------------------------------------- camadas
    "list_layers": ("Lista os nomes das camadas do projeto.", _obj()),
    "select_by_expression": (
        "Seleciona feições por expressão QGIS.",
        _obj({"layer_name": _LAYER, "expression": _s("Ex.: \"campo\" = 'valor'")},
             ["layer_name", "expression"])),
    "create_memory_layer": (
        "Cria uma camada temporária (memória, EPSG:4326) com campos e feições opcionais.",
        _obj({
            "name": _s("Nome da camada"),
            "geometry_type": {"type": "string",
                              "enum": ["Point", "LineString", "Polygon", "MultiPoint",
                                       "MultiLineString", "MultiPolygon"]},
            "fields": {"type": "array", "items": _obj(
                {"name": _S, "type": {"type": "string",
                                      "enum": ["String", "Integer", "Double", "Boolean", "Date"]}},
                ["name"])},
            "features": {"type": "array", "description": "Lista de {geom: WKT, attrs: [valores]}",
                         "items": _obj({"geom": _s("Geometria em WKT"),
                                        "attrs": {"type": "array"}})},
        }, ["name"])),
    "add_vector_layer": (
        "Carrega uma camada vetorial de um arquivo (shp, gpkg, geojson...).",
        _obj({"file_path": _S, "layer_name": _S}, ["file_path"])),
    "add_raster_layer": (
        "Carrega uma camada raster de um arquivo (tif...).",
        _obj({"file_path": _S, "layer_name": _S}, ["file_path"])),
    "remove_layer": (
        "Remove uma camada do projeto. [destrutivo]",
        _obj({"layer_name": _LAYER}, ["layer_name"])),
    "zoom_to_layer": (
        "Ajusta o mapa à extensão da camada.",
        _obj({"layer_name": _LAYER}, ["layer_name"])),
    "export_layer": (
        "Exporta uma camada vetorial para arquivo; pode sobrescrever. [grava arquivo]",
        _obj({"layer_name": _LAYER, "output_path": _S,
              "format": _s("GPKG, ESRI Shapefile, CSV, GeoJSON... (padrão GPKG)")},
             ["layer_name", "output_path"])),
    "rename_layer": (
        "Renomeia uma camada.",
        _obj({"layer_name": _LAYER, "new_name": _S}, ["layer_name", "new_name"])),
    "duplicar_camada_com_ra": (
        "Copia uma camada vetorial para uma nova camada temporária e cria nela a coluna 'RA' "
        "(Região Administrativa). Preenche a RA por localização se 'ra_layer' (polígonos das "
        "RAs) for informado; senão pelo campo codigo_ra, se existir; senão deixa vazia. "
        "A camada original não é alterada.",
        _obj({"layer_name": _LAYER,
              "output_name": _s("Nome da cópia (padrão: <camada>_RA)"),
              "ra_layer": _s("Camada de polígonos das RAs, para preencher por localização"),
              "ra_name_field": _s("Campo com o nome da RA em ra_layer (padrão: 1º campo texto)")},
             ["layer_name"])),

    # ---------------------------------------------------- geoprocessamento
    "run_buffer": (
        "Buffer. Distância em unidades do CRS da camada (metros se CRS métrico).",
        _obj({"input_layer": _LAYER, "distance": _N, "segments": _I, "output_name": _OUT},
             ["input_layer", "distance"])),
    "run_intersection": (
        "Interseção entre duas camadas.",
        _obj({"input_layer": _LAYER, "overlay_layer": _LAYER, "output_name": _OUT},
             ["input_layer", "overlay_layer"])),
    "run_difference": (
        "Diferença (entrada menos sobreposição).",
        _obj({"input_layer": _LAYER, "overlay_layer": _LAYER, "output_name": _OUT},
             ["input_layer", "overlay_layer"])),
    "run_union": (
        "União de duas camadas.",
        _obj({"input_layer": _LAYER, "overlay_layer": _LAYER, "output_name": _OUT},
             ["input_layer", "overlay_layer"])),
    "run_dissolve": (
        "Dissolve feições, opcionalmente agrupando por campo.",
        _obj({"input_layer": _LAYER, "field": _s("Campo de agrupamento (opcional)"),
              "output_name": _OUT}, ["input_layer"])),
    "run_clip": (
        "Recorta uma camada pelos limites de outra.",
        _obj({"input_layer": _LAYER, "overlay_layer": _LAYER, "output_name": _OUT},
             ["input_layer", "overlay_layer"])),
    "run_merge_layers": (
        "Mescla várias camadas vetoriais em uma.",
        _obj({"input_layers": {"type": "array", "items": _S}, "output_name": _OUT},
             ["input_layers"])),
    "run_reproject": (
        "Reprojeta uma camada para outro CRS.",
        _obj({"input_layer": _LAYER, "target_crs": _s("Ex.: EPSG:31983"), "output_name": _OUT},
             ["input_layer", "target_crs"])),
    "run_centroids": (
        "Gera os centroides das feições.",
        _obj({"input_layer": _LAYER, "output_name": _OUT}, ["input_layer"])),
    "run_convex_hull": (
        "Gera o fecho convexo das feições.",
        _obj({"input_layer": _LAYER, "output_name": _OUT}, ["input_layer"])),
    "run_simplify": (
        "Simplifica geometrias.",
        _obj({"input_layer": _LAYER, "tolerance": _N, "output_name": _OUT}, ["input_layer"])),
    "run_spatial_join": (
        "Junta atributos por localização (interseção).",
        _obj({"input_layer": _LAYER, "join_layer": _LAYER, "output_name": _OUT,
              "join_type": {"type": "string", "enum": ["one-to-many", "one-to-one"]}},
             ["input_layer", "join_layer"])),
    "list_algorithms": (
        "Lista algoritmos do Processing (id e nome), filtrando por texto. Máx. 200.",
        _obj({"search_text": _S})),
    "run_algorithm": (
        "Executa QUALQUER algoritmo do Processing. Nomes de camada em 'params' viram a camada "
        "do projeto. Use get_algorithm_help para os nomes exatos dos parâmetros. [pode gravar arquivo]",
        _obj({"algorithm_id": _s("Ex.: native:extractbyattribute"),
              "params": {"type": "object", "description": "Parâmetros do algoritmo (chaves em maiúsculas)"},
              "output_name": _s("Se informado, a saída vira camada com este nome")},
             ["algorithm_id", "params"])),

    # --------------------------------------------------------------- layout
    "list_layouts": ("Lista os layouts de impressão do projeto.", _obj()),
    "export_layout_pdf": (
        "Exporta um layout para PDF. [grava arquivo]",
        _obj({"layout_name": _S, "output_path": _S}, ["layout_name", "output_path"])),
    "export_layout_image": (
        "Exporta um layout para imagem. [grava arquivo]",
        _obj({"layout_name": _S, "output_path": _S, "dpi": _I},
             ["layout_name", "output_path"])),

    # ---------------------------------------------------------- expressões
    "calculate_field": (
        "Calcula um campo por expressão QGIS (cria o campo se não existir) e grava na camada. [altera dados]",
        _obj({"layer_name": _LAYER, "field_name": _S, "expression": _S,
              "field_type": {"type": "string",
                             "enum": ["String", "Integer", "Double", "Boolean", "Date"]},
              "only_selected": _B},
             ["layer_name", "field_name", "expression"])),
    "filter_layer": (
        "Aplica filtro (subset string) à camada.",
        _obj({"layer_name": _LAYER, "expression": _S}, ["layer_name", "expression"])),
    "clear_filter": (
        "Remove o filtro da camada.",
        _obj({"layer_name": _LAYER}, ["layer_name"])),

    # ------------------------------------------------------------ edição
    "add_features": (
        "Adiciona feições a uma camada vetorial. [altera dados]",
        _obj({"layer_name": _LAYER,
              "features": {"type": "array", "description":
                           "Lista de {geom: '<WKT>', attrs: {campo: valor}}",
                           "items": _obj({"geom": _s("Geometria em WKT, no CRS da camada"),
                                          "attrs": {"type": "object"}})}},
             ["layer_name", "features"])),
    "update_features": (
        "Atualiza atributos das feições que casam com a expressão. [altera dados]",
        _obj({"layer_name": _LAYER,
              "expression": _s("Expressão QGIS, ex.: \"tipo\" = 'via'"),
              "attributes": {"type": "object", "description": "{campo: novo_valor}"}},
             ["layer_name", "expression", "attributes"])),
    "delete_features": (
        "Apaga as feições que casam com a expressão. [destrutivo]",
        _obj({"layer_name": _LAYER, "expression": _s("Expressão QGIS")},
             ["layer_name", "expression"])),
    "add_field": (
        "Cria um campo novo e vazio na camada. [altera dados]",
        _obj({"layer_name": _LAYER, "field_name": _S,
              "field_type": {"type": "string",
                             "enum": ["String", "Integer", "Double", "Boolean", "Date"]},
              "length": _I, "precision": _I},
             ["layer_name", "field_name"])),
    "delete_field": (
        "Remove um campo da camada. [destrutivo]",
        _obj({"layer_name": _LAYER, "field_name": _S}, ["layer_name", "field_name"])),

    # ---------------------------------------------------------- estatística
    "get_field_statistics": (
        "Estatísticas de um campo numérico: contagem, nulos, mín, máx, média, soma, mediana, desvio.",
        _obj({"layer_name": _LAYER, "field": _S}, ["layer_name", "field"])),
    "get_unique_values": (
        "Valores distintos de um campo (máx. 1000). Use antes de categorizar ou filtrar.",
        _obj({"layer_name": _LAYER, "field": _S, "limit": _I}, ["layer_name", "field"])),
    "get_raster_stats": (
        "Estatísticas de uma banda raster: mín, máx, média, desvio, no-data.",
        _obj({"layer_name": _LAYER, "band": _I}, ["layer_name"])),

    # -------------------------------------------------- simbologia / canvas
    "set_layer_style": (
        "Símbolo único: cor, tamanho/espessura, contorno e opacidade.",
        _obj({"layer_name": _LAYER,
              "color": _s("Cor do preenchimento: '#ff0000', 'red' ou '255,0,0'"),
              "size": _s("Tamanho do ponto ou espessura da linha, em mm"),
              "outline_color": _S, "outline_width": _N,
              "opacity": _s("0 a 1")},
             ["layer_name"])),
    "set_categorized_style": (
        "Cores por valor único de um campo (máx. 100 valores).",
        _obj({"layer_name": _LAYER, "field": _S,
              "colors": {"type": "object", "description": "{valor: cor} (opcional)"}},
             ["layer_name", "field"])),
    "set_graduated_style": (
        "Classes graduadas sobre um campo numérico, com rampa de cores.",
        _obj({"layer_name": _LAYER, "field": _S, "classes": _I,
              "mode": {"type": "string",
                       "enum": ["EqualInterval", "Quantile", "Jenks", "StdDev", "Pretty"]},
              "color_start": _S, "color_end": _S},
             ["layer_name", "field"])),
    "set_labels": (
        "Liga ou desliga rótulos a partir de um campo ou expressão.",
        _obj({"layer_name": _LAYER, "field": _s("Nome do campo ou expressão QGIS"),
              "enabled": _B, "size": _N, "color": _S},
             ["layer_name"])),
    "set_layer_opacity": (
        "Opacidade da camada, de 0 (transparente) a 1 (opaca).",
        _obj({"layer_name": _LAYER, "opacity": _N}, ["layer_name", "opacity"])),
    "add_basemap": (
        "Adiciona um mapa de fundo XYZ (precisa de internet).",
        _obj({"source": {"type": "string",
                         "enum": ["osm", "opentopomap", "esri_satellite", "esri_topo",
                                  "carto_light", "carto_dark"]},
              "layer_name": _S})),
    "set_canvas_extent": (
        "Move o mapa para a extensão informada.",
        _obj({"xmin": _N, "ymin": _N, "xmax": _N, "ymax": _N,
              "crs": _s("CRS das coordenadas, ex.: EPSG:4326 (padrão: o do mapa)")},
             ["xmin", "ymin", "xmax", "ymax"])),
    "create_print_layout": (
        "Cria um layout A4 com um mapa e, se informado, um título.",
        _obj({"layout_name": _S, "title": _S,
              "orientation": {"type": "string", "enum": ["landscape", "portrait"]}},
             ["layout_name"])),

    # ------------------------------------- Planos de Serviço SLU-DF (Anexo G)
    "slu_info_edital": (
        "Regras do Anexo G do edital SLU-DF (Pregão 90005/2026): serviços P1-P12, siglas "
        "(CC, CS, VA, VE, MA, ME, VL, LE, FR, PE, TR), camadas, campos, códigos de circuito, "
        "RAs por lote, Tabela 4 de equipamentos. Consulte antes de montar um plano.",
        _obj({"servico": _s("Opcional: P1..P12 ou sigla, para detalhar um serviço")})),
    "slu_criar_gdb": (
        "Cria o File Geodatabase vazio do Plano de Serviço no padrão do Anexo G (ex.: CC01.gdb): "
        "camadas com nomes padronizados, campos, apelidos, domínios e SIRGAS 2000/UTM 23S. Para "
        "serviços sob demanda, com 'limite_df' já grava 1 polígono por turno. [grava arquivo]",
        _obj({"servico": _s("P1..P12 ou sigla (CC, CS, VA, VE, MA...)"),
              "lote": {"type": "integer", "enum": [1, 2, 3]},
              "pasta_saida": _s("Pasta onde o .gdb será criado"),
              "sobrescrever": _B, "carregar": _B,
              "limite_df": _s("Sob demanda: arquivo vetorial com o limite do DF (opcional)"),
              "turnos": {"type": "array", "items": {"type": "string",
                                                    "enum": ["Diurno", "Noturno"]}},
              "numero_equipes": _I},
             ["servico", "lote", "pasta_saida"])),
    "slu_validar_gdb": (
        "Confere um .gdb contra o Anexo G: camadas/campos/CRS, lote, Código Circuito, Código "
        "RA (e RAs do lote), Nome do Circuito, frequência x dias, ciclo/semana, horários, "
        "tipos, endereçamento e regras topológicas (single part, 50-130/200 m, overlap, "
        "intersect, linhas/pontos dentro do polígono, ponto sobre linha, 1 início e 1 fim). "
        "Serviço e lote saem do nome do arquivo. 'relatorio_xlsx' grava o relatório completo. "
        "[relatorio_xlsx grava arquivo]",
        _obj({"gdb_path": _S, "servico": _S, "lote": _I,
              "topologia_linhas": {"type": "boolean",
                                   "description": "Confere overlap/intersect entre linhas "
                                                  "(padrão true; mais lento)"},
              "relatorio_xlsx": _s("Caminho do relatório .xlsx (opcional)"),
              "carregar_erros": {"type": "boolean",
                                 "description": "Adiciona camada de pontos com os problemas"},
              "parametros": {"type": "object", "description":
                             "Varrição manual (P5): valores do edital para as regras do método "
                             "({nome: valor}); o que faltar fica com o padrão. Nomes: "
                             "teto_km_varredor, teto_preferido_km_varredor, "
                             "media_alvo_km_varredor, varredores_por_equipe, "
                             "dias_trabalho_semana, semanas_mes, tamanho_medio (por_dia ou "
                             "simples), turmas_domingo, max_avulsos_a3/a2/a1, encosta_m, "
                             "ponto_borda_m, espalhado_pedaco_m e os outros de "
                             "varricao_manual.PARAMETROS"}},
             ["gdb_path"])),
    "slu_preencher_atributos": (
        "Preenche no .gdb os campos que o Anexo G define por regra: lote, frequência e Nome do "
        "Circuito (dos dias/ciclo/RA), tipo de serviço (do código), ciclo/semana padrão, "
        "Código RA de linhas e pontos (do polígono), turno, extensão da sarjeta. Faz backup "
        "do .gdb antes. [altera dados]",
        _obj({"gdb_path": _S, "servico": _S, "lote": _I,
              "sobrescrever": {"type": "boolean",
                               "description": "true recalcula também campos já preenchidos"},
              "backup": _B}, ["gdb_path"])),
    "slu_recodificar_por_ra": (
        "Acerta o Código Circuito pela região: os 3º e 4º dígitos indicam o grupo da RA (ex.: "
        "25 = Plano Piloto, 23 = Sudoeste/Cruzeiro, 22 = Lago Norte). Circuito novo ou que "
        "mudou de RA (ex.: depois do ajuste da frota ou do redesenho) ganha o código do grupo "
        "da RA com o próximo número livre, em todas as camadas e no nome. [altera dados]",
        _obj({"gdb_path": _S,
              "referencia": _s("Plano original (.gdb): só mudam os circuitos novos ou que "
                               "mudaram de RA em relação a ele"),
              "servico": _S, "lote": _I}, ["gdb_path"])),
    "slu_exportar_xlsx": (
        "Gera a TABELA .xlsx do plano (item 3.1.2) com as tabelas de atributos do .gdb: uma "
        "aba por camada, cabeçalhos do Anexo G, horários HH:MM:SS. [grava arquivo]",
        _obj({"gdb_path": _S, "saida_xlsx": _S}, ["gdb_path", "saida_xlsx"])),
    "slu_gerar_programacao_trimestral": (
        "Gera a programação trimestral .xlsx dos serviços sob demanda (P3, P4, P7-P12; seção 7, "
        "Tabela 5): todos os dias do trimestre agrupados por semana. [grava arquivo]",
        _obj({"servico": _S, "lote": _I, "ano": _I,
              "trimestre": {"type": "integer", "enum": [1, 2, 3, 4]}, "saida_xlsx": _S},
             ["servico", "lote", "ano", "trimestre", "saida_xlsx"])),
    "slu_gerar_docx": (
        "Gera o TEXTO .docx do Plano de Serviço (item 3.1.1) em Arial 12/14 com as seções "
        "exigidas; 'dados' preenche seções ({título: texto}); com 'gdb_path' inclui o quadro "
        "de circuitos. [grava arquivo]",
        _obj({"servico": _S, "lote": _I, "saida_docx": _S, "empresa": _S,
              "dados": {"type": "object", "description":
                        "Títulos: O que é o serviço; Tipo de material coletado; Local de origem "
                        "e destinação final do material; Planejamento das rotas e frequências; "
                        "Veículos utilizados e placas; Tipos de caminhões utilizados; Pessoal da "
                        "operação; Horários; Procedimentos operacionais; Equipe e contatos-chave"},
              "gdb_path": _S}, ["servico", "lote", "saida_docx"])),
    "slu_exportar_shapefile": (
        "Exporta o .gdb para shapefile (o edital, item 7.8, pede mapas em .shp). Nomes de campo "
        "são cortados em 10 caracteres; o retorno traz o mapa de nomes. [grava arquivo]",
        _obj({"gdb_path": _S, "pasta_saida": _S}, ["gdb_path", "pasta_saida"])),
    "slu_gerar_plano": (
        "Gera de uma vez os arquivos do Plano de Serviço (item 3.1): .gdb (novo ou "
        "'gdb_existente'), .xlsx (atributos e/ou programação trimestral) e .docx, numa pasta "
        "<servico>_<lote>. [grava arquivo]",
        _obj({"servico": _S, "lote": _I, "pasta_saida": _S, "ano": _I, "trimestre": _I,
              "gdb_existente": _s("Usar este .gdb já preenchido em vez de criar um vazio"),
              "empresa": _S, "dados_texto": {"type": "object"},
              "limite_df": _S, "turnos": {"type": "array", "items": _S},
              "numero_equipes": _I, "carregar": _B},
             ["servico", "lote", "pasta_saida"])),

    "slu_redesenhar_coleta": (
        "Redesenha um plano de coleta existente (CC0X/CS0X .gdb) sobre a rede viária, no padrão "
        "do Anexo G e com os lotes do novo edital: traduz as linhas atuais para a rede, tira o "
        "que ficou em outro lote, calcula as vias de passagem pela rede (respeitando a mão), "
        "corta em 50-130 m, refaz polígonos, início/fim, Código RA, nome e endereçamento. "
        "Grava um .gdb NOVO (o atual não muda), um GeoPackage de pendências e a validação. "
        "Demora alguns minutos. [grava arquivo]",
        _obj({"gdb_atual": _s("Plano atual, ex.: E:/.../Gdb/CC01.gdb"),
              "rede_gdb": _s("Rede viária, ex.: E:/.../Vias/RedeNetworkAnalyst.gdb"),
              "rede_camada": _s("Camada de linhas da rede (padrão ArquivoRua)"),
              "sentidos": _s("GeoPackage com ID e o campo de sentido (ArquivoRua.gpkg)"),
              "campo_sentido": _s("Campo com FT/TF para mão única (padrão sentido_proposto)"),
              "respeitar_sentido": _B,
              "vias_endereco": _s("Shapefile de vias com o campo Endereco"),
              "regioes": _s("Shapefile das RAs com ra_cira e Lote"),
              "pasta_saida": _S,
              "circuitos": {"type": "array", "items": _I,
                            "description": "Só estes códigos (para teste)"},
              "buffer_poligono": _N, "restaurar_shx": _B, "sobrescrever": _B, "carregar": _B,
              "ajustar_frota": {"type": "boolean", "description":
                                "Junta circuitos (mesmos dias/horário/RA, vizinhos) até cada "
                                "dia e turno caber na frota do Anexo R"},
              "distancia_fusao": _s("Distância máxima entre circuitos para juntar, em m "
                                    "(padrão 1500)")},
             ["gdb_atual", "rede_gdb", "regioes", "pasta_saida"])),

    "slu_separar_mistos": (
        "Separa os circuitos MISTOS de um plano de coleta (CC0X/CS0X .gdb), como pede o "
        "Roteiro SLU 2026 (item 2.4.3): os contêineres viram circuitos de munk só de "
        "contêineres — diários continuam diários; os demais em pares seg-qua-sex / ter-qui-sáb, "
        "um par por munk (nenhum dia vazio) — equilibrados pelo tempo (6 min por contêiner + "
        "deslocamento pela malha na velocidade da via, até 77 km/h); o porta a porta vira "
        "circuito próprio equilibrado em km com os vizinhos dos mesmos dias; o que passar de "
        "1,5 × o km típico é dividido em circuitos de outros dias da semana (distantes da garagem "
        "ficam inteiros, até 14 t, para seguir a frota do edital). Grava uma CÓPIA "
        "(o original não muda) e valida. Demora alguns minutos com a rede. [grava arquivo]",
        _obj({"gdb_atual": _s("Plano atual, ex.: E:/.../Gdb/CC01.gdb"),
              "saida_gdb": _s("Cópia de saída, ex.: E:/.../Saida/CC01_roteiro2026.gdb"),
              "rede_gdb": _s("Rede viária (RedeNetworkAnalyst.gdb); sem ela, linha reta"),
              "rede_camada": _s("Camada da rede (padrão ArquivoRua)"),
              "sentidos": _s("GeoPackage com ID e sentido_proposto (ArquivoRua.gpkg)"),
              "vias_osm_match": _s("ArquivoRua_OSM_Sentidos_Propostos.gpkg (ID → osm_id)"),
              "vias_osm": _s("vias_osm_referencia.gpkg (maxspeed e highway do OSM)"),
              "veiculos_conteiner": _s("Munks para os contêineres (padrão: os livres do "
                                       "edital)"),
              "km_alvo_porta": {"type": "number", "description": "Km típico do porta a porta (padrão: mediana do plano)"},
              "garagens": {"type": "array", "items": {"type": "string"},
                           "description": "Garagens em 'lat,lon' (WGS84); com elas, o porta a "
                                          "porta a mais de km_distante da garagem fica inteiro "
                                          "(hora extra aceita, frota do edital) e só divide "
                                          "pelo peso"},
              "tabela_rd": _s("Planilha de RDs (TabelaPadrão.xlsx): tempo e peso reais por "
                              "circuito"),
              "km_distante": _N, "t_viagem_distante": _N,
              "min_por_conteiner": _N, "vel_max_kmh": _N, "sobrescrever": _B},
             ["gdb_atual", "saida_gdb"])),

    "slu_planilha_soltura": (
        "Gera a planilha de soltura (.xlsx) de um plano de coleta: veículo, placa, horário e "
        "circuito por dia e turno. Dimensiona a frota pelos circuitos (cada circuito com "
        "veículo fixo, sem sobreposição de horário; códigos VA01, VA02...). Abas Soltura, "
        "Frota (placas a preencher), Grade semanal, Resumo e Circuitos. [grava arquivo]",
        _obj({"gdb_path": _S, "saida_xlsx": _S,
              "intervalo_min": _s("Folga mínima entre circuitos do mesmo veículo (padrão 60)"),
              "dois_turnos": {"type": "boolean",
                              "description": "Veículo pode fazer diurno e noturno (padrão true)"},
              "prefixo_veiculo": _s("Prefixo dos códigos de veículo (padrão VA)")},
             ["gdb_path", "saida_xlsx"])),

    # ----------------------------------------------------------- avançado
    "execute_code": (
        "Executa código PyQGIS arbitrário no QGIS e devolve o que foi impresso. "
        "Só funciona se 'Permitir execução de código Python' estiver marcado no painel. "
        "Use print() para devolver informação. [avançado, pode fazer qualquer coisa]",
        _obj({"code": _s("Código Python. 'iface', 'QgsProject' e 'processing' já estão disponíveis."),
              "return_variable": _s("Nome de uma variável definida pelo código, para devolver o valor")},
             ["code"])),
}

# App "Planos do Contrato": o Claude lê o edital e monta o perfil do contrato por MCP
try:
    from .planos.specs import SPECS as _PLANOS
except ImportError:
    from planos.specs import SPECS as _PLANOS
TOOLS.update(_PLANOS)
