
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from xml.etree.ElementTree import ParseError
from datetime import timedelta
from streamlit_extras.metric_cards import style_metric_cards


from streamlit_option_menu import option_menu
from pages_streamlit.population_et_food import pop
from pages_streamlit.reduction_cost import reduc_cost
from pages_streamlit.slot_recherche import slot
from pages_streamlit.calcul_expedition import calcul_expe
from pages_streamlit.temps_exploration import exploration
from pages_streamlit.calcul_bonus_t3 import calcul_bonus
from pages_streamlit.prod_planete import calcul_prod
from pages_streamlit.scanner_ina import inactif
from pages_streamlit.fusion import repartition_fusion
from pages_streamlit.lootbox import lootbox
from pages_streamlit.orion import orion
from pages_streamlit.orion_comparaison import comparaison_orion
from pages_streamlit.univers import catalogue_univers, parametres_univers

try:
    st.set_page_config(
        page_title="Ogame v11",
        page_icon="📊",
        layout="wide",
    )
except:
    pass



hide_streamlit_style = """
<style>
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}

div.block-container{padding-top:2rem;}

div[role="listbox"] ul {
    background-color: #1E90FF;
}
 
</style>

"""
st.markdown(hide_streamlit_style, unsafe_allow_html=True) 

st.markdown("<h1 style='text-align: center; color: white;'>Ogame v11 </h1>", unsafe_allow_html=True )

type = {0 : 'Total'}
        # 1 : 'Eco',
        # 2 : 'Research',
        # 3 : 'Militaire',
        # 4 : 'Militaire lost',
        # 5 : 'Militaire construit',
        # 6 : 'Militaire Détruit',
        # 7 : 'Honor',
        # 8 : 'FdV',
        # 9 : 'Eco FdV',
        # 10 : 'Techno FdV',
        # 11 : 'Exploration FdV'}

        
@st.cache_data
def icon(emoji:str):
    """Montre une emoji en icone de page
    
    Args:
        emoji (str): emoji à afficher, comme :":balloon:" """
        
    st.write(
        f'<span style="font-size: 50px; line-height: 1">{emoji}</span>',
        unsafe_allow_html=True
    )


@st.cache_data(show_spinner='Les ordinateurs de bords se préparent...:hourglass:', ttl=timedelta(hours=24))
def load_data():
    """_summary_

    Returns
    -------
    data
        Data des couts en ressources
    data_pop
        Data des populations en fonction du niveau du batiments
    cost_v9
        Cout des batiments v11 (fichier original)
    """
    data = pd.read_excel('data_cost.xlsx', sheet_name=0)
    data_pop = pd.read_excel('data_cost.xlsx', sheet_name=1)
    cost_v9 = pd.read_excel('cost_v9.xlsx', sheet_name=1)
    return data, data_pop, cost_v9

# Menu sidebar
PAGES_ORION = {
    'Missions Orion (Experiment)': orion,
    'Comparatif Orion (Experiment)': comparaison_orion,
}

with st.sidebar:
    selected = option_menu('Menu', ['Cout v11', 'Lootbox', 'Population', 'Production', 'Scanner inactif', 'Slot recherche', 'Expedition', 'Reduction cout', 'Fusion 2026', *PAGES_ORION],
                           icons=["currency-dollar", 'box-seam', 'people-fill', 'file-spreadsheet', 'search', 'gear', 'send', 'graph-down-arrow', 'diagram-3', 'stars', 'grid-3x3'], menu_icon='list', default_index=0,
                           styles={
        "container": {"padding": "5!important", "background-color": "#03152A"},
        "icon": {"color": "#0083B9", "font-size": "28px"}, 
        "nav-link": {"font-size": "16px", "text-align": "left", "margin":"0px", "--hover-color": "#FFFFFF"},
        "nav-link-selected": {"background-color": "#2C3845"},
    })
    
if selected == 'Fusion 2026':
    repartition_fusion()
    st.stop()

if selected == 'Lootbox':
    lootbox(load_data()[0])
    st.stop()

with st.sidebar:
    try:
        univers = st.selectbox("Univers", catalogue_univers(), format_func=str, key="univers_selection")
        regles = parametres_univers(univers)
        st.session_state.univers = univers.nom
        st.session_state.id_univers = univers.numero
        st.session_state.vitesse_eco = int(regles["speed"])
        st.session_state.vitesse_allie = int(regles["speedFleetPeaceful"])
        st.session_state.top1 = int(float(regles.get("topScore") or 0))
    except (OSError, ValueError, KeyError, ParseError) as error:
        st.error(f"Chargement des univers Gameforge impossible. {error}")
        st.stop()
    st.write(f'Vitesse éco : {st.session_state["vitesse_eco"]} \n \n')
    st.title('by Tomlora  v05/12/2026')
    


if selected in PAGES_ORION:
    PAGES_ORION[selected](univers, regles)
    st.stop()

data, data_pop, cost_v9 = load_data()


def cost_cumul(race, dat, level_act, level_max, niveau_monument_rocheux, millions:bool):
    """Calcule le cumul des couts d'un batiment ou d'une recherche

    Parameters
    ----------
    race : str
        Race ogame v9
    dat : str
        Nom du batiment
    level_act : int
        Niveau du batiment actuel
    level_max : int
        Niveau du batiment à atteindre (objectif)
    niveau_monument_rocheux : int
        Niveau du batiment mouvement rocheux

    Returns
    -------
    DataFrame
        DataFrame comportant les couts par niveau + le total pour chaque type de ressources
    """
    level_act = level_act + 1
    
    tri = data[data['Name FR'] == dat]
       
    level_list = []
    metal = []
    crystal = []
    deut = []
    energy = []
        
    for level in range(level_act, level_max+1):
        level_list.append(str(level))
        metal.append(round(tri[f'metal cost {level}'].values[0],1) * (1-niveau_monument_rocheux/100))
        crystal.append(round(tri[f'crystal cost {level}'].values[0],1) * (1-niveau_monument_rocheux/100))
        deut.append(round(tri[f'deut cost {level}'].values[0],1) * (1-niveau_monument_rocheux/100))
        energy.append(round(tri[f'energy cost {level}'].values[0],1))
        
        
    level_list.append('Cumul')    
    metal.append(round(np.sum(metal),1))
    crystal.append(round(np.sum(crystal),1))
    deut.append(round(np.sum(deut),1))
    energy.append(round(np.sum(energy),1))
    
    df = pd.DataFrame([metal, crystal, deut, energy], columns=level_list, index=['Metal', 'Crystal', 'Deut', 'Energy'])
    
    
    for column in df.columns:
        df[column] = round(df[column], 3)
        
        if millions:
            df[column] = round(df[column] / 1000,2)
        df[column] = df[column].astype(str)
    
    if millions:
        unite_de_mesure = 'millions'  
    else:  
        unite_de_mesure = 'milliers'
        
    return df, unite_de_mesure

 
if selected == 'Cout v11':    
    # title du dashboard

    style_metric_cards(background_color='#03152A', border_color='#0083B9', border_left_color='#0083B9', border_size_px=1, box_shadow=False, border_radius_px=0)
    
    st.write("Calcule le cout unitaire et cumulé d'un batiment ou d'une recherche V11")

    race = st.radio('Selectionner la race', data['Lifeform'].unique(), horizontal=True)
    type = st.radio('Batiment/Recherche', ['Batiment', 'Recherche'], horizontal=True)

    if type == 'Batiment':
        st.session_state.data_type = data[data['Type'] == 'Building']
    else:
        st.session_state.data_type = data[data['Type'] != 'Building']
        
    st.session_state.name = st.session_state['data_type'][st.session_state['data_type']['Lifeform'] == race]['Name FR'].unique()

    name = st.selectbox(f'Selectionner le {type}', st.session_state['name'])

    level_act = st.slider('Level actuel', 0, 90, 0 )
    level_max = st.slider('Level à atteindre', level_act, 90, 0)
    
    millions = st.checkbox('Afficher les coûts en millions', help='Si non coché, en milliers')

    if race == "Rocas" and type == 'Batiment':
        bonus_reduc = st.slider('Niveau Monument Rocheux', 0, 30, 0)
        niveau_reduc_ressource = st.slider('Niveau Centre de recherche sur les mineraux', 0, 30, 0)

        if name in ['Ferme cristalline ', 'Enclave de méditation ']:
            bonus_reduc_ressource = niveau_reduc_ressource * 0.5
            bonus_reduc += bonus_reduc_ressource
        
        st.write(bonus_reduc)
    else:
        bonus_reduc = 0
        
    if type == 'Recherche':
        bonus_reduc = st.slider('Centre de recherche', 0, 30, 0)
        st.session_state.centre_race = st.selectbox('Centre de recherche ', data['Lifeform'].unique())
        
        # if st.session_state['centre_race'] == 'Méca' or st.session_state['centre_race'] == 'Kaelesh':
        #     facteur = 0.25 # reduction de 0,25 par niv
        # else:
        #     facteur = 0.5 # reduction de 0,5 par niv
        
        facteur = 0.25
        
        bonus_reduc = bonus_reduc * facteur
        st.write(bonus_reduc) 
        
        

    df_cout, unite_de_mesure = cost_cumul(race, name, level_act, level_max, bonus_reduc, millions)
    
    df_cout_str = df_cout.copy()
    

    st.write(df_cout_str.drop('Cumul', axis=1))
    
    col1, col2, col3, col4 = st.columns(4)
    
    col1.metric(f'Metal nécessaire ({unite_de_mesure})', df_cout.loc['Metal', 'Cumul'])
    col2.metric(f'Cristal nécessaire ({unite_de_mesure})', df_cout.loc['Crystal', 'Cumul'])
    col3.metric(f'Deut nécessaire ({unite_de_mesure})', df_cout.loc['Deut', 'Cumul'])
    col4.metric(f'Energie nécessaire ({unite_de_mesure})', df_cout.loc['Energy', 'Cumul'])
    
    col1_graph, col2_graph = st.columns(2)
    
    fig = px.pie(df_cout,
                    df_cout.index,
                    'Cumul',
                    color=df_cout.index,
                    title=f'Coût {name}',
                    color_discrete_sequence=['brown', 'cyan', 'green', 'orange'])

    col1_graph.plotly_chart(fig, theme=None)
    
    df_cout_t = df_cout.T.copy()
    
    df_cout_t.drop('Cumul', axis=0, inplace=True)
    
    fig_res = go.Figure()
    
    color_dict = {'Metal' : 'brown', 'Crystal' : 'cyan', 'Deut' : 'green', 'Energy' : 'orange'}
    for res in ['Metal', 'Crystal', 'Deut', 'Energy']:
        fig_res.add_trace(go.Line(x=df_cout_t.index,
                                  y=df_cout_t[res],
                                  name=res,
                                  line={'color' : color_dict[res]}) ) 

 
    fig_res.update_layout(title=f'Evolution Coût ({unite_de_mesure})',
                          xaxis_title='Niveau',
                          yaxis_title='Ressources')
    fig_res.update_xaxes(tickmode='linear')
    fig_res.update_yaxes(showgrid=False) 
    col2_graph.plotly_chart(fig_res)




elif selected == 'Population':
    pop(data)
    
elif selected == 'Production':
    calcul_prod(data)
    
elif selected == 'Scanner inactif':
    inactif(type, univers.api)
    
elif selected == 'Reduction cout':
    reduc_cost(data)
    
elif selected == 'Slot recherche':
    slot(data, cost_v9)
    
elif selected == 'Expedition':
    calcul_expe()
    
elif selected == 'Exploration':
    exploration()
    
elif selected == 'Calcul bonus T3':

    calcul_bonus()
