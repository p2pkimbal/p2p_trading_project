

# Path to your Excel file
# Update this path as needed
FILE_PATH = "draft_input_FORMAT_P2P_optimisation.xlsx"

# you may comment,used in the output file name
comment = "test_MILP_output"



# ---------------------------
# 0. LIBRARY IMPORTS
# ---------------------------
# import pandapower as pp
# import pandapower.networks as pn
import gurobipy as gp
from gurobipy import Model, GRB
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import networkx as nx
from collections import defaultdict
import numpy as np
import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.patches import Patch
import openpyxl
import time
import pandas as pd

# Set Pandas display option to show all columns
pd.set_option('display.max_columns', None)

Date = pd.read_excel(
    FILE_PATH,
    sheet_name='demand',
    engine='openpyxl'
)['Date']

solar_parameters_df = pd.read_excel(
    FILE_PATH,
    sheet_name='solar_parameters',
    engine='openpyxl'
)

battery_parameters_df = pd.read_excel(
    FILE_PATH,
    sheet_name='battery_parameters',
    engine='openpyxl'
)

solar_generation_df = pd.read_excel(
    FILE_PATH,
    sheet_name='solar_generation',
    engine='openpyxl'
).drop('Date', axis=1)

reservation_purchase_price_df = pd.read_excel(
    FILE_PATH,
    sheet_name='reservation_purchase_price',
    engine='openpyxl'
).drop('Date', axis=1)

reservation_sale_price_df = pd.read_excel(
    FILE_PATH,
    sheet_name='reservation_sale_price',
    engine='openpyxl'
).drop('Date', axis=1)

feed_in_tariff_df = pd.read_excel(
    FILE_PATH,
    sheet_name='feed_in_tariff',
    engine='openpyxl'
).drop('Date', axis=1)

tou_tariff_df = pd.read_excel(
    FILE_PATH,
    sheet_name='tou_tariff',
    engine='openpyxl'
).drop('Date', axis=1)

demand_df = pd.read_excel(
    FILE_PATH,
    sheet_name='demand',
    engine='openpyxl'
).drop('Date', axis=1)


margins_df = pd.read_excel(
    FILE_PATH,
    sheet_name= 'margins',
    engine = 'openpyxl'
)



solar_parameters_df = solar_parameters_df

battery_parameters_df = battery_parameters_df

solar_generation_df = solar_generation_df

reservation_purchase_price_df = reservation_purchase_price_df

reservation_sale_price_df = reservation_sale_price_df

feed_in_tariff_df = feed_in_tariff_df

tou_tariff_df = tou_tariff_df

demand_df = demand_df


T = len([col for col in solar_generation_df.columns if (col != "participant_id" and col != 'Date')])  # Time periods
participant_id = solar_generation_df['participant_id'].tolist()




# P2P margin rates (also, includes LuOS - local use of network service charge)
p2p_trade_margin =  margins_df.loc[margins_df['param'] == 'p2p_trade_margin']['value'].iloc[0]         # P2P trader margin (%) on the total P2P trading amount.
desired_margin = margins_df.loc[margins_df['param'] == 'desired_margin']['value'].iloc[0]   # Desired margin for P2P trader
p2p_trade_margin_binary =  margins_df.loc[margins_df['param'] == 'p2p_trade_margin_binary']['value'].iloc[0]

M = 1000000                # Big-M constant for constraints




def sets(battery_df,solar_df,participant_id):
    sets = {}

    for id in participant_id:
        battery_charge = battery_df.loc[battery_df['participant_id'] == id, 'max_charge_kWh'].iloc[0]
        solar_capacity = solar_df.loc[solar_df['participant_id'] == id, 'pv_capacity_kW'].iloc[0]

        if battery_charge == 0 and solar_capacity == 0:
            sets[id] = "A"
        elif battery_charge == 0 and solar_capacity != 0:
            sets[id] = "B"
        elif battery_charge != 0 and solar_capacity == 0:
            sets[id] = "C"
        elif battery_charge != 0 and solar_capacity != 0:
            sets[id] = "D"

    A = [id for id, set in sets.items() if set == "A"]
    B = [id for id, set in sets.items() if set == "B"]
    C = [id for id, set in sets.items() if set == "C"]
    D = [id for id, set in sets.items() if set == "D"]

    return A,B,C,D

A,B,C,D = sets(battery_df= battery_parameters_df, solar_df= solar_parameters_df, participant_id= solar_generation_df['participant_id'].tolist())
participant_set = len(solar_generation_df['participant_id'].tolist())                      # Households
hh_A_set = len(A)
hh_B_set = len(B)
hh_C_set = len(C)
hh_D_set = len(D)


hh_battery_set = list(set(C)|set(D))
hh_solar_set = list(set(B)|set(D))
hh_prosumer = list(set(B) | set(C) | set(D))
hh_population = list(participant_id)

env = gp.Env(empty=True)

env.setParam("WLSACCESSID", "265a5e66-1a59-45d7-a8d8-807d568f2365")
env.setParam("WLSSECRET", "3e0897be-e277-4ae0-8959-de2547b58f93")
env.setParam("LICENSEID", 2696512)  # KIMBAL

# env.setParam("WLSACCESSID", "fe6ceac0-a971-4f39-9b22-df1886f3d9e2")
# env.setParam("WLSSECRET", "f450fe8f-9657-44da-8b5b-a6ca976e2497")
# env.setParam("LICENSEID", 2688311) # TLG


env.start()




import socket
socket.gethostbyname("token.gurobi.com")


### Now, defining the indices rto be used by all sets:

# Build mapping: household_id -> row index
hh_index = {hh_id: idx for idx, hh_id in enumerate(hh_population)}



start_time = time.time()  # start timer
# Initialize model
model = gp.Model("test", env=env)





# ------------- Energy Purchase Variables -----------------
v_EGU = model.addVars(hh_population, T, name="EGU", lb=0)       # Energy from retailer for use
v_EGB = model.addVars(hh_battery_set , T, name="EGB", lb=0)       # Energy from retailer to charge battery
v_EPU = model.addVars(hh_population, T, name="EPU", lb=0)       # Energy from P2P market for use
v_EPB = model.addVars(hh_battery_set, T, name="EPB", lb=0)       # Energy from P2P market to charge battery


# ------------- Energy Generation Variables ----------------
v_ESU = model.addVars(hh_solar_set, T, name="ESU", lb=0)       # Generated for own use
v_ESB = model.addVars(D, T, name="ESB", lb=0)       # Generated to charge own battery
v_ESG = model.addVars(hh_solar_set, T, name="ESG", lb=0)       # Generated to sell to retailer
v_ESP = model.addVars(hh_solar_set, T, name="ESP", lb=0)       # Generated to sell to P2P market

# ------------- Battery Discharge Variables ----------------
v_EBU = model.addVars(hh_battery_set, T, name="EBU", lb=0)       # Discharged for own use
v_EBG = model.addVars(hh_battery_set, T, name="EBG", lb=0)       # Discharged to sell to retailer
v_EBP = model.addVars(hh_battery_set, T, name="EBP", lb=0)       # Discharged to sell to P2P market


# ------------- Battery State and Binary Decisions ---------
v_B   = model.addVars(hh_battery_set, T, name="B", lb=0)                              # Battery level

v_Y   = model.addVars(hh_battery_set, T, vtype=GRB.BINARY, name="Y")                  # Charging decision
v_Z   = model.addVars(hh_battery_set, T, vtype=GRB.BINARY, name="Z")                  # Discharging decision

# ------------- P2P Market Binary Decisions ----------------
v_I   = model.addVars(hh_population, T, vtype=GRB.BINARY, name="I")                  # P2P buying decision
v_U   = model.addVars(hh_population, T, vtype=GRB.BINARY, name="U")                  # P2P selling decision

# ------------- Market Clearing Price ----------------------
v_P   = model.addVars(T, name="Price", lb=0)                                  # Market price (continuous)

model.update()



## Reservation Prices and tariffs
p_RetailTariff = tou_tariff_df.drop(columns=["participant_id"]).values
p_ReservationPurchasePrice = reservation_purchase_price_df.drop(columns=["participant_id"]).values
p_LCOE = solar_parameters_df['lcoe'].values
p_LCOS = battery_parameters_df['lcos'].values
p_FeedInTariff = feed_in_tariff_df.drop(columns=["participant_id"]).values
p_ReservationSalePrice = reservation_sale_price_df.drop(columns=["participant_id"]).values

# Household demand
p_Demand = demand_df.drop(columns=["participant_id"]).values

# Household solar generation
p_PVGeneration = solar_generation_df.drop(columns=["participant_id"]).values

# Household battery parameters
p_B_init = battery_parameters_df['initial_charge_kWh'].values
p_Cmin = battery_parameters_df['min_charge_kWh'].values
p_Cmax = battery_parameters_df['max_charge_kWh'].values
p_ChargeRate = battery_parameters_df['charging_rate_kWh'].values
p_eta_ch = battery_parameters_df['charging_efficiency'].values
p_eta_dis = battery_parameters_df['discharging_efficiency'].values



p_ReservationPurchasePrice = ( (1 - desired_margin)/(1 + p2p_trade_margin) )*p_RetailTariff

p_ReservationSalePrice = ( (1 + desired_margin)/(1 - p2p_trade_margin) )*p_FeedInTariff



# ## Linear objective formulation - MILP Problem

purchase_cost_from_DISCOM = (
    # 1. Cost: Retailer purchase (use and battery charging)
    gp.quicksum(p_RetailTariff[hh_index[i],t]*(v_EGU[i, t]) for i in hh_population for t in range(T) )

    + gp.quicksum(p_RetailTariff[hh_index[i],t] * v_EGB[i,t] for i in hh_battery_set for t in range(T))

)



if p2p_trade_margin_binary == 1:
    purchase_cost_from_P2P = (

        # 2. Cost: P2P market purchase (use and battery charging)
        gp.quicksum(p_ReservationPurchasePrice[hh_index[i], t]*(1 + p2p_trade_margin)*(v_EPU[i, t]) for i in hh_population for t in range(T)  )

        + gp.quicksum(p_ReservationPurchasePrice[hh_index[i], t]*(1 + p2p_trade_margin)*(v_EPB[i, t]) for i in hh_battery_set for t in range(T)  )


    )
else:
    purchase_cost_from_P2P = (

        # 2. Cost: P2P market purchase (use and battery charging)
        gp.quicksum( (p_ReservationPurchasePrice[hh_index[i], t] + p2p_trade_margin)*(v_EPU[i, t]) for i in hh_population for t in range(T)  )

        + gp.quicksum( (p_ReservationPurchasePrice[hh_index[i], t] + p2p_trade_margin)*(v_EPB[i, t]) for i in hh_battery_set for t in range(T)  )


    )



solar_generation_costs = (
    # 3. Cost: Household generation to charge battery + self-consumption + sell to retailer + sell to P2P market
    gp.quicksum(p_LCOE[hh_index[i]] * (v_ESB[i, t]) for i in D for t in range(T))
    + gp.quicksum(p_LCOE[hh_index[i]]*(v_ESU[i, t] + v_ESG[i, t] + v_ESP[i, t]) for i in hh_solar_set for t in range(T)  )

)



battery_discharge_costs = (
    # 4. Cost: (optional) for charging if needed
    gp.quicksum(p_LCOS[hh_index[i]]*(v_ESB[i, t]) for i in D for t in range(T))
    + gp.quicksum( p_LCOS[hh_index[i]]*(v_EGB[i, t] + v_EPB[i, t] + v_EBG[i, t] + v_EBP[i, t] + v_EBU[i,t]) for i in hh_battery_set for t in range(T) ) # change update by PT - testing incorporation of EBU

)



revenue_from_selling_to_grid = (
    # 5. Revenue: Energy sold to retailer (from generation + battery discharge)
    gp.quicksum(p_FeedInTariff[hh_index[i],t] * (v_ESG[i, t]) for i in hh_solar_set for t in range(T))
    + gp.quicksum(p_FeedInTariff[hh_index[i],t] * (v_EBG[i, t]) for i in hh_battery_set for t in range(T)  )

)



if p2p_trade_margin_binary ==1 :
    revenue_from_selling_to_P2P = (
        # 6. Revenue: Energy sold to P2P market (from generation + battery discharge)
        gp.quicksum(p_ReservationSalePrice[hh_index[i],t]*(1 - p2p_trade_margin)*(v_ESP[i, t]) for i in hh_solar_set for t in range(T) )
        + gp.quicksum(p_ReservationSalePrice[hh_index[i],t]*(1 - p2p_trade_margin)*(v_EBP[i, t]) for i in hh_battery_set for t in range(T)  )
    )
else:
    revenue_from_selling_to_P2P = (
        # 6. Revenue: Energy sold to P2P market (from generation + battery discharge)
        gp.quicksum( (p_ReservationSalePrice[hh_index[i],t] - p2p_trade_margin)*(v_ESP[i, t]) for i in hh_solar_set for t in range(T) )
        + gp.quicksum( (p_ReservationSalePrice[hh_index[i],t] - p2p_trade_margin)*(v_EBP[i, t]) for i in hh_battery_set for t in range(T)  )
    )



objective = 0
objective += purchase_cost_from_DISCOM
objective += purchase_cost_from_P2P
objective += solar_generation_costs
objective += battery_discharge_costs
objective -= revenue_from_selling_to_grid
objective -= revenue_from_selling_to_P2P



# Set objective
model.setObjective(objective, GRB.MINIMIZE)


# Demand balance constraints for each household at each time period

for i in A:
    for t in range(T):
        model.addConstr(
            v_EGU[i, t] + v_EPU[i, t] == p_Demand[hh_index[i], t],
            name=f"demand_balance_hh{i}_t{t}"
        )

for i in B:
    for t in range(T):
        model.addConstr(
            v_EGU[i, t] + v_ESU[i, t] + v_EPU[i, t] == p_Demand[hh_index[i], t],
            name=f"demand_balance_hh{i}_t{t}"
        )

for i in C:
    for t in range(T):
        model.addConstr(
            v_EGU[i, t] + v_EBU[i, t] + v_EPU[i, t] == p_Demand[hh_index[i], t],
            name=f"demand_balance_hh{i}_t{t}"
        )

for i in D:
    for t in range(T):
        model.addConstr(
            v_EGU[i, t] + v_EBU[i, t] + v_ESU[i, t] + v_EPU[i, t] == p_Demand[hh_index[i], t],
            name=f"demand_balance_hh{i}_t{t}"
        )


# PV Output Constraints

for i in B:
    for t in range(T):
        model.addConstr(
            v_ESU[i, t] + v_ESG[i, t] + v_ESP[i, t]  <= p_PVGeneration[hh_index[i], t],
            name=f"p_PVGeneration_limit_hh{i}_t{t}"
        )

for i in D:
    for t in range(T):
        model.addConstr(
            v_ESU[i, t] + v_ESB[i, t] + v_ESG[i, t] + v_ESP[i, t]  <= p_PVGeneration[hh_index[i], t],
            name=f"p_PVGeneration_limit_hh{i}_t{t}"
        )

# Battery Constraints

# EQUATION 4
# EQUATION 5

# Battery balance constraints

for i in C:
    for t in range(1,T):  # t > 0
        model.addConstr(
            v_B[i, t] == v_B[i, t-1]
            + p_eta_ch[hh_index[i]] * (v_EGB[i, t] + v_EPB[i, t] )
            - (1 / p_eta_dis[hh_index[i]]) * (v_EBG[i, t] +  v_EBP[i, t] + v_EBU[i, t]),
            name=f"battery_balance_hh{i}_t{t}"
        )

for i in D:
    for t in range(1,T):  # t > 0
        model.addConstr(
            v_B[i, t] == v_B[i, t-1]
            + p_eta_ch[hh_index[i]] * (v_EGB[i, t] + v_EPB[i, t] + v_ESB[i,t])
            - (1 / p_eta_dis[hh_index[i]]) * (v_EBG[i, t] +  v_EBP[i, t] + v_EBU[i, t]),
            name=f"battery_balance_hh{i}_t{t}"
        )

for i in hh_battery_set:
    model.addConstr(
        v_B[i, 0] == p_B_init[hh_index[i]],
        name=f"battery_initial_hh{i}"
    )

# EQUATION 6
# Battery charge and discharge limits
# Battery charge and discharge limits, ensuring that the battery charge at each household 𝑖 and time t is within the minimum and maximum charge limits

for i in hh_battery_set:
    for t in range(T):
        model.addConstr(
            v_B[i, t] >= p_Cmin[hh_index[i]],
            name=f"min_consumption_hh{i}_t{t}"
        )
        model.addConstr(
            v_B[i, t] <= p_Cmax[hh_index[i]],
            name=f"max_consumption_hh{i}_t{t}"
        )

# EQUATION 7
# Battery charge constraints
# Battery charge rate constraint, limiting the total charging energy to the battery for each household 𝑖 and time t across all sinks — Grid (EGB), P2P (EPB), and Use (ESB)

for i in C:
    for t in range(T):
        model.addConstr(
            v_EGB[i, t] + v_EPB[i, t] <= p_ChargeRate[hh_index[i]]*v_Y[i, t],
            name=f"battery_charge_rate_hh{i}_t{t}"
        )

for i in D:
    for t in range(T):
        model.addConstr(
            v_EGB[i, t] + v_ESB[i, t] + v_EPB[i, t] <= p_ChargeRate[hh_index[i]]*v_Y[i, t],
            name=f"battery_charge_rate_hh{i}_t{t}"
        )

# EQUATION 8
# Battery discharge constraints
# Battery discharge rate constraint, limiting the total discharging energy from the battery for each household 𝑖 and time t across all sinks — Grid (EBG), P2P (EBP), and Use (EBU).

for i in hh_battery_set:
    for t in range(T):
        model.addConstr(
            v_EBG[i, t] + v_EBP[i, t] + v_EBU[i, t] <= p_ChargeRate[hh_index[i]]*v_Z[i, t],
            name=f"battery_discharge_rate_hh{i}_t{t}"
        )

# EQUATION 9
# No simultaneous charge and discharge.

model.addConstrs( (v_Y[i, t] + v_Z[i, t] <= 1 for i in hh_battery_set for t in range(T) ), name = "battery_charge_discharge_exclusivity_hh_t")
model.update()


# Trading and Pricing Constraints

# EQUATION 10
for i in hh_population:
    for t in range(T):
        model.addConstr(
            p_ReservationPurchasePrice[hh_index[i], t] + M*(1 - v_I[i, t]) >= v_P[t], #making change in reservation price
            name=f"p2p_trading_limit_hh_buy{i}_t{t}"
        )

# EQUATION 11
#for i in hh_population:
for i in hh_prosumer:
    for t in range(T):
        model.addConstr(
            p_ReservationSalePrice[hh_index[i], t] - M*(1 - v_U[i, t]) <= v_P[t], # making change in reservation price logic
            name=f"p2p_trading_limit_hh_sell{i}_t{t}"
        )



# EQUATION 12

for i in list(set(A) | set(B)):
    for t in range(T):
        model.addConstr(
            #v_EPU[i, t] + v_EPB[i, t] <= p_Demand[i, t]*v_U[i, t],
            v_EPU[i, t]  <= p_Demand[hh_index[i], t]*v_I[i,t],  # change made by PT, we believe this to be a typo in the base model paper
            name=f"p2p_purchase_leq_unmet_demand_hh{i}_t{t}"
        )

for i in hh_battery_set:
    for t in range(T):
        model.addConstr(
            #v_EPU[i, t] + v_EPB[i, t] <= p_Demand[i, t]*v_U[i, t],
            v_EPU[i, t] + v_EPB[i, t] <= p_Demand[hh_index[i], t]*v_I[i,t], # change made by PT, we believe this to be a typo in the base model paper
            name=f"p2p_purchase_leq_unmet_demand_hh{i}_t{t}"
        )

# EQUATION 13

for i in B:
    for t in range(T):
        model.addConstr(
            v_ESP[i, t] <= p_PVGeneration[hh_index[i], t]*v_U[i,t],
            name=f"equation_13.1_hh_{i}_t{t}"
        )

for i in C:
    for t in range(T):
        model.addConstr(
            v_EBP[i, t] <= p_Cmax[hh_index[i]]*v_U[i, t],
            name=f"equation_13.2_hh_{i}_t{t}"
        )

for i in D:
    for t in range(T):
        model.addConstr(
            v_ESP[i,t] +v_EBP[i, t] <= p_Cmax[hh_index[i]]*v_U[i, t] + p_PVGeneration[hh_index[i],t]*v_U[i,t],  #Correction change made by PT 
            name=f"equation_13.2_hh_{i}_t{t}"
        )
        
# EQUATION 14

for i in hh_population:
    for t in range(T):
            model.addConstr(
                v_I[i, t] + v_U[i, t] <= 1,
                name=f"equation_14_hh_{i}_t{t}"
            )


# EQUATION 15
# Trading amount in P2P market is balanced across all households at each time period.

model.addConstrs(
    ( gp.quicksum( v_EPU[i, t] for i in hh_population ) + gp.quicksum( v_EPB[i, t] for i in hh_battery_set )
      ==  gp.quicksum( v_ESP[i, t] for i in hh_solar_set )  + gp.quicksum( v_EBP[i, t] for i in hh_battery_set ) for t in range(T)),
    name="equation_15_t"
)

model.update()

# model.write("base_model.mps")   # Save the model to a file
# model_with_p2p = gp.read("base_model.mps", env)  # Load for local solve
# model_without_p2p = gp.read("base_model.mps", env)  # Load for remote/P2P solve

model.optimize()

end_time = time.time()  # end timer
elapsed_seconds = end_time - start_time


# Check status
if model.status == GRB.OPTIMAL:
    print("     ")
    print(f"Model solved successfully in the time {elapsed_seconds:.2f} for iteration {iter}")
    print("     ")

    #performance_curve[iter] = elapsed_seconds
elif model.status == GRB.INFEASIBLE:
    print("     ")
    print(f"Model is infeasible for iteration {iter}")
    print("     ")


################################################

if p2p_trade_margin_binary == 1:
    purchase_cost_from_P2P_price = (

        # 2. Cost: P2P market purchase (use and battery charging)
        gp.quicksum(v_P[t]*(1 + p2p_trade_margin)*(v_EPU[i, t]) for i in hh_population for t in range(T)  )

        + gp.quicksum( v_P[t]*(1 + p2p_trade_margin)*(v_EPB[i, t]) for i in hh_battery_set for t in range(T)  )


    )
else:
    purchase_cost_from_P2P_price = (

        # 2. Cost: P2P market purchase (use and battery charging)
        gp.quicksum( ( v_P[t] + p2p_trade_margin)*(v_EPU[i, t]) for i in hh_population for t in range(T)  )

        + gp.quicksum( ( v_P[t] + p2p_trade_margin)*(v_EPB[i, t]) for i in hh_battery_set for t in range(T)  )


    )

if p2p_trade_margin_binary ==1 :
    revenue_from_selling_to_P2P_price = (
        # 6. Revenue: Energy sold to P2P market (from generation + battery discharge)
        gp.quicksum(p_ReservationSalePrice[hh_index[i],t]*(1 - p2p_trade_margin)*(v_ESP[i, t]) for i in hh_solar_set for t in range(T) )
        + gp.quicksum(p_ReservationSalePrice[hh_index[i],t]*(1 - p2p_trade_margin)*(v_EBP[i, t]) for i in hh_battery_set for t in range(T)  )
    )
else:
    revenue_from_selling_to_P2P_price = (
        # 6. Revenue: Energy sold to P2P market (from generation + battery discharge)
        gp.quicksum( (p_ReservationSalePrice[hh_index[i],t] - p2p_trade_margin)*(v_ESP[i, t]) for i in hh_solar_set for t in range(T) )
        + gp.quicksum( (p_ReservationSalePrice[hh_index[i],t] - p2p_trade_margin)*(v_EBP[i, t]) for i in hh_battery_set for t in range(T)  )
    )

total_costs_with_p2p = purchase_cost_from_DISCOM.getValue() + purchase_cost_from_P2P_price.getValue() + solar_generation_costs.getValue() + battery_discharge_costs.getValue() - revenue_from_selling_to_grid.getValue() - revenue_from_selling_to_P2P_price.getValue()



def extract_var_to_df(var_dict, var_name, population_set,set,T):
    data = []

    for i in population_set:
        row = []
        if i not in set:
            row = [0.0] * len(T)
        elif i in set:
            for t in T:
                val = var_dict[i, t].X  # Gurobi variable value
                row.append(val)
        data.append(row)

    # Create DataFrame: rows = households, columns = time blocks
    df = pd.DataFrame(
        data,
        index=[i for i in population_set],  # household_id as raw index
        columns=[f"T{t+1}" for t in T]
    )
    df.index.name = "participant_id"  # optional; removes extra column header
    df = df.reset_index()  # Round values to 2 decimal places
    return df.round(2)

def extract_single_index_var_to_df(var_dict, var_name, T):
    data = [var_dict[t].X for t in T]  # Extract variable values
    df = pd.DataFrame([data], columns=[f"{var_name}_t{t+1}" for t in T])
    return df.round(2)




T = [i for i in range(0,T)]
df_EGU = extract_var_to_df(v_EGU, "EGU", population_set = hh_population, set = hh_population ,T = T)
df_EGB = extract_var_to_df(v_EGB, "EGB", population_set= hh_population, set = hh_battery_set,T = T)
df_EPU = extract_var_to_df(v_EPU, "EPU", population_set= hh_population, set = hh_population , T = T)
df_EPB = extract_var_to_df(v_EPB, "EPB", population_set= hh_population, set = hh_battery_set, T = T)
df_ESU = extract_var_to_df(v_ESU, "ESU", population_set= hh_population, set = hh_solar_set, T = T)
df_ESB = extract_var_to_df(v_ESB, "ESB", population_set= hh_population, set = D, T = T)
df_ESG = extract_var_to_df(v_ESG, "ESG", population_set= hh_population, set =  hh_solar_set, T = T)
df_ESP = extract_var_to_df(v_ESP, "ESP", population_set= hh_population, set = hh_solar_set, T= T)
df_EBG = extract_var_to_df(v_EBG, "EBG", population_set= hh_population, set = hh_battery_set, T = T)
df_EBP = extract_var_to_df(v_EBP, "EBP", population_set= hh_population, set = hh_battery_set, T = T)
df_EBU = extract_var_to_df(v_EBU, "EBU", population_set= hh_population, set = hh_battery_set, T = T)

df_I = extract_var_to_df(v_I, "I", population_set= hh_population, set = hh_population, T = T).round(0)  # Buying indicator
df_U = extract_var_to_df(v_U, "U", population_set= hh_population, set = hh_prosumer, T = T).round(0)  # Selling indicator

v_P_df = extract_single_index_var_to_df(v_P, "P2P_MCP_", T)  # Market clearing price





import matplotlib.pyplot as plt

def get_total_energy_from_source(var_dict, hh_set, T):
    return np.round( (gp.quicksum(var_dict[i, t].X for i in hh_set for t in T)).getValue(),4)

# Replace these with your actual variable dictionaries
total_from_retailer = get_total_energy_from_source(v_EGU, hh_set = hh_population, T = T)
total_from_solar    = get_total_energy_from_source(v_ESU, hh_set = hh_solar_set, T = T)
total_from_battery  = get_total_energy_from_source(v_EBU, hh_set = hh_battery_set, T = T)
total_from_p2p      = get_total_energy_from_source(v_EPU, hh_set = hh_population, T = T)

# Prepare data for pie chart
labels = ['Retailer', 'Solar', 'Battery', 'P2P']
sizes = [total_from_retailer, total_from_solar, total_from_battery, total_from_p2p]
colors = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99']

# Plot
plt.figure(figsize=(6,6))
plt.pie(sizes, labels=labels, autopct='%1.1f%%', colors=colors, startangle=140)
plt.title("Share of Energy Sources Meeting Household Demand - WITH P2P")
plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle.
plt.show()



for i in hh_population:
    for t in T:
        model.addConstr(v_EPU[i, t] == 0, name=f"Disable_P2P_Buy_for_use_{i}_{t}")


for i in hh_battery_set:
    for t in T:
        
        model.addConstr(v_EPB[i, t] == 0, name=f"Disable_P2P_Buy_for_charge_{i}_{t}")
        model.addConstr(v_EBP[i, t] == 0, name=f"Disable_battery_discharge_to_sell_to_P2P_{i}_{t}")

for i in hh_solar_set:
    for t in T:
        model.addConstr(v_ESP[i, t] == 0, name=f"Disable_sell_to_P2P_{i}_{t}")



model.update()
model.setParam("PreSparsify", 2)
model.optimize()

total_costs_no_p2p = model.ObjVal

df_EGU_no_p2p = extract_var_to_df(v_EGU, "EGU", population_set = hh_population, set = hh_population ,T = T)
df_EGB_no_p2p = extract_var_to_df(v_EGB, "EGB", population_set= hh_population, set = hh_battery_set,T = T)
df_EPU_no_p2p = extract_var_to_df(v_EPU, "EPU", population_set= hh_population, set = hh_population , T = T)
df_EPB_no_p2p = extract_var_to_df(v_EPB, "EPB", population_set= hh_population, set = hh_battery_set, T = T)
df_ESU_no_p2p = extract_var_to_df(v_ESU, "ESU", population_set= hh_population, set = hh_solar_set, T = T)
df_ESB_no_p2p = extract_var_to_df(v_ESB, "ESB", population_set= hh_population, set = D, T = T)
df_ESG_no_p2p = extract_var_to_df(v_ESG, "ESG", population_set= hh_population, set =  hh_solar_set, T = T)
df_ESP_no_p2p = extract_var_to_df(v_ESP, "ESP", population_set= hh_population, set = hh_solar_set, T= T)
df_EBG_no_p2p = extract_var_to_df(v_EBG, "EBG", population_set= hh_population, set = hh_battery_set, T = T)
df_EBP_no_p2p = extract_var_to_df(v_EBP, "EBP", population_set= hh_population, set = hh_battery_set, T = T)
df_EBU_no_p2p = extract_var_to_df(v_EBU, "EBU", population_set= hh_population, set = hh_battery_set, T = T)


def get_total_energy_from_source(var_dict, hh_set, T):
    return sum(var_dict[i, t].X for i in hh_set for t in T)

# Replace these with your actual variable dictionaries
total_from_retailer = get_total_energy_from_source(v_EGU, hh_population, T)
total_from_solar    = get_total_energy_from_source(v_ESU, hh_solar_set, T)
total_from_battery  = get_total_energy_from_source(v_EBU, hh_battery_set, T)
total_from_p2p      = get_total_energy_from_source(v_EPU, hh_population, T)

# Prepare data for pie chart
labels = ['Retailer', 'Solar', 'Battery', 'P2P']
sizes = [total_from_retailer, total_from_solar, total_from_battery, total_from_p2p]
colors = ['#ff9999', '#66b3ff', '#99ff99', '#ffcc99']

# Plot
plt.figure(figsize=(6,6))
plt.pie(sizes, labels=labels, autopct='%1.1f%%', colors=colors, startangle=140)
plt.title("Share of Energy Sources Meeting Household Demand - WITHOUT P2P")
plt.axis('equal')  # Equal aspect ratio ensures that pie is drawn as a circle.
plt.show()


savings_with_p2p = (total_costs_no_p2p - total_costs_with_p2p )/total_costs_no_p2p * 100  # Percentage savings






# === Plotting
import matplotlib.pyplot as plt
import numpy as np

# === Inputs ===
price_grid = p_RetailTariff     # Shape (hh_set, T)
pv_cost = p_LCOE                # Scalar
battery_cost = p_LCOS           # Scalar

def compute_costs(df_EGU, df_EGB, df_EPU, df_EPB, df_ESG, df_ESP, v_P_df, price_grid, pv_cost, battery_cost):
    # Convert all energy frames to NumPy arrays (excluding 'participant_id')
    EGU_vals = df_EGU.drop(columns='participant_id').values
    EGB_vals = df_EGB.drop(columns='participant_id').values
    EPU_vals = df_EPU.drop(columns='participant_id').values
    EPB_vals = df_EPB.drop(columns='participant_id').values
    ESG_vals = df_ESG.drop(columns='participant_id').values
    ESP_vals = df_ESP.drop(columns='participant_id').values
    EBP_vals = df_EBP.drop(columns='participant_id').values

    # Sanity check: all must match price_grid shape
    assert EGU_vals.shape == price_grid.shape, "Shape mismatch: EGU vs price_grid"
    
    # Grid energy cost
    cost_grid = np.sum((EGU_vals + EGB_vals) * price_grid)

    # === P2P cost (element-wise per time block)
    p2p_prices = v_P_df.values.flatten()   # shape (T,)
    total_p2p_energy = EPU_vals + EPB_vals  # shape (hh_set, T)
    cost_p2p = np.sum(total_p2p_energy * p2p_prices)  # broadcast multiply

    # PV & battery costs (handle both scalars and arrays)
    pv_system_cost = np.sum(pv_cost)        # Works for both scalars and arrays
    battery_system_cost = np.sum(battery_cost)  # Works for both scalars and arrays

    # Revenue from grid (sell to grid)
    revenue_grid = -1 * np.sum(ESG_vals * price_grid)

    total_p2p_sell_energy = EBP_vals + ESP_vals  # shape (hh_set, T)
    # Revenue from P2P (sell to peers)
    revenue_p2p = -1 * np.sum(total_p2p_sell_energy * p2p_prices)

    # Return as list of floats (ensure scalar conversion)
    return [
        float(cost_grid),
        float(cost_p2p),
        float(pv_system_cost),
        float(battery_system_cost),
        float(revenue_grid),
        float(revenue_p2p)
    ]

# === Rest of your code remains unchanged ===

# === Compute component breakdowns
costs_with_p2p = compute_costs(
    df_EGU, df_EGB, df_EPU, df_EPB,
    df_ESG, df_ESP, v_P_df,
    price_grid, pv_cost, battery_cost
)

costs_no_p2p = compute_costs(
    df_EGU_no_p2p, df_EGB_no_p2p, df_EPU_no_p2p, df_EPB_no_p2p,
    df_ESG_no_p2p, df_ESP_no_p2p, v_P_df,
    price_grid, pv_cost, battery_cost
)



labels = [
    "Energy cost - grid", "Energy cost - P2P", 
    "Cost - PV system", "Cost - Battery",
    "Revenue from grid", "Revenue from P2P"
]

x = np.arange(2)
width = 0.6

fig, ax = plt.subplots(figsize=(10, 6))

data = np.array([costs_no_p2p, costs_with_p2p]).T
bottom = np.zeros(2)

colors = ['#1f77b4', '#d62728', "#fffb0e", '#2ca02c', "#67aabd", "#efac30"]

bottom_pos = np.zeros(2)
bottom_neg = np.zeros(2)
plotted_labels = set()

bottom_pos = np.zeros(2)
bottom_neg = np.zeros(2)
bar_handles = []
final_labels = []

bottom_pos = np.zeros(2)
bottom_neg = np.zeros(2)
bar_handles = []
final_labels = []

for i in range(len(labels)):
    values = data[i]
    color = colors[i]

    # Positive stacking
    pos = values > 0
    bars_pos = ax.bar(x[pos], values[pos], width, bottom=bottom_pos[pos], color=color)
    
    for j, val in enumerate(values):
        if val > 0:
            ax.text(
                x[j],                          # X-position
                bottom_pos[j] + val / 2,      # Y-position (center of bar)
                f"{val:.1f} INR",                 # Label text
                ha='center', va='center', fontsize=9, color='white'
            )
    bottom_pos[pos] += values[pos]

    # Negative stacking
    neg = values < 0
    bars_neg = ax.bar(x[neg], values[neg], width, bottom=bottom_neg[neg], color=color)

    for j, val in enumerate(values):
        if val < 0:
            ax.text(
                x[j],
                bottom_neg[j] + val / 2,
                f"{val:.1f} INR",
                ha='center', va='center', fontsize=9, color='white'
            )
    bottom_neg[neg] += values[neg]

    # Append legend handle if applicable
    if len(bars_pos) > 0:
        bar_handles.append(bars_pos[0])
        final_labels.append(labels[i])
    elif len(bars_neg) > 0:
        bar_handles.append(bars_neg[0])
        final_labels.append(labels[i])



ax.legend(bar_handles, final_labels)
ax.set_xticks(x)
ax.set_xticklabels(["Only purchase/sell through grid", "Grid and P2P"])
ax.set_ylabel("Cost/Revenue (INR)")
ax.set_xlabel("Scenarios")
ax.set_title(
    f"""Cost Breakdown
Costs without P2P: {total_costs_no_p2p:.2f} INR
Costs with P2P: {total_costs_with_p2p:.2f} INR
Savings with P2P: {savings_with_p2p:.2f}%""",
    fontsize=12
)
ax.axhline(0, color='black', linewidth=0.8)
ax.axhline(0, color='black')

plt.tight_layout()
plt.show()





grid_energy = df_EGU.drop(columns='participant_id') + df_EGB.drop(columns='participant_id')
solar_energy = df_ESU.drop(columns='participant_id') + df_ESB.drop(columns='participant_id')
battery_energy = df_EBU.drop(columns='participant_id')
p2p_energy = df_EPU.drop(columns='participant_id') + df_EPB.drop(columns='participant_id')


grid_sum = grid_energy.sum(axis=0).values
solar_sum = solar_energy.sum(axis=0).values
battery_sum = battery_energy.sum(axis=0).values
p2p_sum = p2p_energy.sum(axis=0).values


demand_sum = p_Demand.sum(axis=0)  # Assuming p_Demand is shape (hh_set, T)


import matplotlib.pyplot as plt

T = grid_sum.shape[0]
x = np.arange(T)
width = 0.8

fig, ax = plt.subplots(figsize=(12, 6))

plot_colors = {
    
    'Grid': '#1f77b4',
    'Solar': "#fffb0e",
    'Battery': '#137e13',
    'P2P': '#be2a17'
}

# Stacked bars
ax.bar(x, grid_sum, width, label='Grid',color = plot_colors['Grid'])
ax.bar(x, solar_sum, width, bottom=grid_sum, label='Solar', color= plot_colors['Solar'])
ax.bar(x, battery_sum, width, bottom=grid_sum + solar_sum, label='Battery', color= plot_colors['Battery'])
ax.bar(x, p2p_sum, width, bottom=grid_sum + solar_sum + battery_sum, label='P2P', color = plot_colors['P2P'])


# Dashed demand line
ax.plot(x, demand_sum, color='black', linestyle='--', linewidth=2, marker='o', label='Total Demand')

# Axis labels & legend
ax.set_xlabel("Time Block (Hour)")
ax.set_ylabel("Energy (kWh)")
ax.set_title("Electricity Consumption Patterns")
ax.legend()
ax.set_xticks(x)
ax.set_xticklabels([f"{t+1}" for t in range(T)], rotation=90)
#ax.set_ylim(0, 1.1 * max(demand_sum.max(), (grid_sum + solar_sum + battery_sum + p2p_sum).max()))


plt.tight_layout()
plt.show()



import matplotlib.pyplot as plt
import numpy as np

# --- Aggregate energy values across households ---
p2p_vals = df_EPU.drop(columns='participant_id') + df_EPB.drop(columns='participant_id')
pv_vals = df_ESU.drop(columns='participant_id') + df_ESB.drop(columns='participant_id') \
         + df_ESG.drop(columns='participant_id') + df_ESP.drop(columns='participant_id')
battery_vals = df_EBU.drop(columns='participant_id')  # or add df_EBG, df_EBP if needed

p2p_sum = p2p_vals.sum(axis=0).values
pv_sum = pv_vals.sum(axis=0).values
battery_sum = battery_vals.sum(axis=0).values
demand_sum = p_Demand.sum(axis=0)  # shape (T,)

# --- Prices (shape should be (T,))
retail_price = np.mean(p_RetailTariff, axis=0)         # Average across households
feedin_price = np.mean(p_FeedInTariff, axis=0)                              # shape (T,)
p2p_price = v_P_df.values.flatten()                # shape (T,)

# --- Time axis ---
# T = len(p2p_sum)
x = np.arange(T)

# --- Plot ---
fig, ax1 = plt.subplots(figsize=(12, 6))

# Primary Y-axis: Energy
ax1.plot(x, p2p_sum, label="P2P Energy (kWh)", color = plot_colors['P2P'], linewidth=2, linestyle='--')
ax1.plot(x, pv_sum, label="PV Output (kWh)", color= plot_colors['Solar'], linewidth=2, linestyle='--')
ax1.plot(x, demand_sum, label="Demand (kWh)", color='black', linewidth=2, linestyle='--')
ax1.plot(x, battery_sum, label="Battery Output (kWh)", color= plot_colors['Battery'], linewidth=2, linestyle='--')

ax1.set_xlabel("Time Block")
ax1.set_ylabel("Energy (kWh)")
ax1.set_xticks(x)
ax1.set_xticklabels([f"{t+1}" for t in range(T)], rotation=90)
ax1.legend(loc='upper left')
ax1.grid(True)

# Secondary Y-axis: Price
ax2 = ax1.twinx()
ax2.plot(x, retail_price, label="Retail Tariff (INR/kWh)", color='#1f77b4',  )
ax2.plot(x, feedin_price, label="Feed-in Tariff (INR/kWh)", color='#17becf',)
ax2.plot(x, p2p_price, label="P2P Clearing Price (INR/kWh)", color='#d62728', )

ax2.set_ylabel("Price (INR/kWh)")
ax2.legend(loc='upper right')
ax2.set_ylim([0, max(max(retail_price), max(feedin_price), max(p2p_price))* 1.1])

plt.title("Electricity Usage and Price Trends Over Time")
plt.tight_layout()
plt.show()



import matplotlib.pyplot as plt
import numpy as np

# Drop 'household_id' and sum across households (axis=0 gives timewise total)
esp_sum = df_ESP.drop(columns='participant_id').sum(axis=0).values  # Solar to P2P
ebp_sum = df_EBP.drop(columns='participant_id').sum(axis=0).values  # Battery to P2P

# Trading amount: total energy bought via P2P (should match total sold)
epu_sum = df_EPU.drop(columns='participant_id').sum(axis=0).values
epb_sum = df_EPB.drop(columns='participant_id').sum(axis=0).values
trading_sum = epu_sum + epb_sum


T = len(esp_sum)
x = np.arange(T)
width = 0.8

fig, ax = plt.subplots(figsize=(12, 6))

# Stacked bars
ax.bar(x, esp_sum, width, label="Solar → P2P", color= plot_colors['Solar'])
ax.bar(x, ebp_sum, width, bottom=esp_sum, label="Battery → P2P", color= plot_colors['Battery'])

# Dashed red line for total P2P trade volume
ax.plot(x, trading_sum, color='red', linestyle='--', linewidth=2, marker='o', label="P2P Trading Amount")

# Labels and legend
ax.set_xlabel("Time Block")
ax.set_ylabel("Electricity (kWh)")
ax.set_title("Electricity Sold to P2P by Source and Trading Volume")
ax.set_xticks(x)
ax.set_xticklabels([f"{t+1}" for t in range(T)], rotation=90)
ax.legend()
ax.grid(True)

plt.tight_layout()
plt.show()




# Drop 'participant_id' and sum across households
epu_sum = df_EPU.drop(columns='participant_id').sum(axis=0).values  # P2P used directly
epb_sum = df_EPB.drop(columns='participant_id').sum(axis=0).values  # P2P used to charge battery

# Total P2P trading amount
trading_sum = epu_sum + epb_sum


import matplotlib.pyplot as plt
import numpy as np

T = len(epu_sum)
x = np.arange(T)
width = 0.8

fig, ax = plt.subplots(figsize=(12, 6))

# Stacked bars
ax.bar(x, epu_sum, width, label="P2P → Direct Use", color='#9467bd')
ax.bar(x, epb_sum, width, bottom=epu_sum, label="P2P → Battery Charge", color="#e25f45")

# Dashed red line: total trading amount
ax.plot(x, trading_sum, color='red', linestyle='--', linewidth=2, marker='o', label="P2P Trading Amount")

# Labels and formatting
ax.set_xlabel("Time Block")
ax.set_ylabel("Electricity (kWh)")
ax.set_title("Electricity Bought from P2P by Usage Type and Trading Volume")
ax.set_xticks(x)
ax.set_xticklabels([f"{t+1}" for t in range(T)], rotation=90)
ax.legend()
ax.grid(True)

plt.tight_layout()
plt.show()




hh_ids = df_ESP['participant_id'].values
T = df_ESP.shape[1] - 1  # subtracting household_id
x = np.arange(T)

# Convert to matrix, dropping 'household_id'
EPU_vals = df_EPU.drop(columns='participant_id').values
EPB_vals = df_EPB.drop(columns='participant_id').values
ESP_vals = df_ESP.drop(columns='participant_id').values
EBP_vals = df_EBP.drop(columns='participant_id').values

# Buying = EPU + EPB
buy_matrix = EPU_vals + EPB_vals

# Selling = ESP + EBP
sell_matrix = ESP_vals + EBP_vals



import matplotlib.pyplot as plt
import numpy as np

# Color map: consistent across both plots
hh_set = len(hh_ids)
cmap = plt.cm.get_cmap('tab20', hh_set)
colors = [cmap(i) for i in range(hh_set)]

x = np.arange(T)
labels = [f"{t+1}" for t in x]

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 10), sharex=True, gridspec_kw={'height_ratios': [1, 1]})

# --- Upper: P2P Buying ---
bottom = np.zeros(T)
for i in range(hh_set):
    values = buy_matrix[i]
    ax1.bar(x, values, bottom=bottom, label=f"HH {hh_ids[i]}", color=colors[i])
    bottom += values

ax1.set_title("Electricity BOUGHT from P2P by Each Household")
ax1.set_ylabel("Electricity (kWh)")
ax1.legend(ncol=4, bbox_to_anchor=(1.02, 1), loc='lower left')
ax1.grid(True, linestyle='--', alpha=0.5)
ax1.set_ylim(0, 1.1 * max(buy_matrix.max(), (sell_matrix).max()))

# --- Lower: P2P Selling ---
bottom = np.zeros(T)
for i in range(hh_set):
    values = sell_matrix[i]
    ax2.bar(x, values, bottom=bottom, label=f"HH {hh_ids[i]}", color=colors[i])
    bottom += values

ax2.set_title("Electricity SOLD to P2P by Each Household")
ax2.set_xlabel("Time Block")
ax2.set_ylabel("Electricity (kWh)")
ax2.set_xticks(x)
ax2.set_xticklabels(labels, rotation=90)
ax2.grid(True, linestyle='--', alpha=0.5)
ax2.set_ylim(0, 1.1 * max(buy_matrix.max(), (sell_matrix).max()))

plt.tight_layout()
plt.show()


def create_sell_indicator(df_EBP, df_ESP):
    # Ensure same order and matching participant IDs
    merged_sum = df_EBP.drop(columns="participant_id").values + df_ESP.drop(columns="participant_id").values
    
    # Convert to 1 if non-zero, else 0
    indicator = (merged_sum != 0).astype(int)
    
    # Return as DataFrame keeping participant_id
    result_df = pd.DataFrame(indicator, columns=df_ESP.columns.drop("participant_id"))
    result_df.insert(0, "participant_id", df_ESP["participant_id"].values)
    
    return result_df

# Example usage
sell_indicator_df = create_sell_indicator(df_EPU, df_EPB)



def create_buy_indicator(df_EPU, df_EPB):
    # Ensure same order and matching participant IDs
    merged_sum = df_EPU.drop(columns="participant_id").values + df_EPB.drop(columns="participant_id").values
    
    # Convert to 1 if non-zero, else 0
    indicator = (merged_sum != 0).astype(int)
    
    # Return as DataFrame keeping participant_id
    result_df = pd.DataFrame(indicator, columns=df_EPU.columns.drop("participant_id"))
    result_df.insert(0, "participant_id", df_EPU["participant_id"].values)
    
    return result_df

# Example usage
buy_indicator_df = create_buy_indicator(df_EPU, df_EPB)



import matplotlib.pyplot as plt
import numpy as np

# === Prepare Data ===
hh_ids = df_I['participant_id'].values
T = df_I.shape[1] - 1
x = np.arange(T)
labels = [f"{t+1}" for t in x]

# Drop household_id to get binary matrices
I_vals = buy_indicator_df.drop(columns='participant_id').values  
U_vals = sell_indicator_df.drop(columns='participant_id').values

# Colors consistent for both plots
cmap = plt.cm.get_cmap('tab20', len(hh_ids))
colors = [cmap(i) for i in range(len(hh_ids))]

# === Plotting ===
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 8), sharex=True, gridspec_kw={'height_ratios': [1, 1]})

# --- Upper: Buyers ---
bottom = np.zeros(T)
for i in range(len(hh_ids)):
    values = I_vals[i]
    ax1.bar(x, values, bottom=bottom, label=f"HH {hh_ids[i]}", color=colors[i])
    bottom += values

ax1.set_title("P2P Buying Activity (Binary Indicator v_I)")
ax1.set_ylabel("Buyer Stack")
ax1.grid(True, linestyle='--', alpha=0.5)
ax1.legend(ncol=4, bbox_to_anchor=(1.02, 1), loc='lower left')

# --- Lower: Sellers ---
bottom = np.zeros(T)
for i in range(len(hh_ids)):
    values = U_vals[i]
    ax2.bar(x, values, bottom=bottom, label=f"HH {hh_ids[i]}", color=colors[i])
    bottom += values

ax2.set_title("P2P Selling Activity (Binary Indicator v_U)")
ax2.set_xlabel("Time Block")
ax2.set_ylabel("Seller Stack")
ax2.set_xticks(x)
ax2.set_xticklabels(labels, rotation=90)
ax2.grid(True, linestyle='--', alpha=0.5)

plt.tight_layout()
plt.show()




import pandas as pd
import os
# Collect your DataFrames into two groups
import pandas as pd
import os


import pandas as pd

labels = [
    "Energy cost - grid", "Energy cost - P2P", 
    "Cost - PV system", "Cost - Battery",
    "Revenue from grid", "Revenue from P2P"
]

# Create dataframe for cost comparison
df_costs = pd.DataFrame({
    "Component": labels,
    "No_P2P": costs_no_p2p,
    "With_P2P": costs_with_p2p
})

objective_df = pd.DataFrame({
    "Total_Costs_With_P2P": [total_costs_with_p2p],
    "Total_Costs_No_P2P": [total_costs_no_p2p],
    "Savings_Percentage": [savings_with_p2p]
})

# Collect your DataFrames into two groups
dfs_with_p2p = {
    "EGU": df_EGU,
    "EGB": df_EGB,
    "EBU": df_EBU,
    "EPU": df_EPU,
    "ESB": df_ESB,
    "ESU": df_ESU,
    "EPB": df_EPB,
    "ESG": df_ESG,
    "EBG": df_EBG,
    "ESP": df_ESP,
    "EBP": df_EBP,
    "P2P_flows": v_P_df,
    "Buy_Decision" : buy_indicator_df,
    "Sell_Decision" : sell_indicator_df,
    "EGU_no_p2p": df_EGU_no_p2p,
    "EGB_no_p2p": df_EGB_no_p2p,
    "ESB_no_p2p": df_ESB_no_p2p,
    "EBU_no_p2p": df_EBU_no_p2p,
    "ESU_no_p2p": df_ESU_no_p2p,
    "EPU_no_p2p": df_EPU_no_p2p,
    "EPB_no_p2p": df_EPB_no_p2p,
    "ESG_no_p2p": df_ESG_no_p2p,
    "EBG_no_p2p": df_EBG_no_p2p,
    "ESP_no_p2p": df_ESP_no_p2p,
    "EBP_no_p2p" : df_EBP_no_p2p,
    "p_RetailTariff": tou_tariff_df,
    "p_FeedInTariff": feed_in_tariff_df,
    "p_LCOE": solar_parameters_df[[ 'participant_id','lcoe']],
    "p_LCOS": battery_parameters_df[[ 'participant_id','lcos']],
    "p_Demand": demand_df,
    "df_costs": df_costs,
    "objective_df": objective_df
}

output_dir = "Output"
output_file_p2p = os.path.join(output_dir, "p2p"+ comment + ".xlsx")


# Create directory if it doesn't exist
os.makedirs(output_dir, exist_ok=True)

with pd.ExcelWriter(output_file_p2p, engine="openpyxl") as writer:
    # With P2P sheets
    for sheet_name, df in dfs_with_p2p.items():
        df.to_excel(writer, sheet_name=sheet_name[:31], index=False)



dates = pd.Series(Date.unique()).repeat(T).to_list()
hours = list(range(1, T + 1))
time_blocks = list(range(1, T + 1))

# Flatten all arrays to 1D
purchase_bid = demand_df.drop('participant_id', axis=1).sum().to_numpy().flatten()
sell_bid = solar_generation_df.drop('participant_id', axis=1).sum().to_numpy().flatten()
mcv = (df_EBP.drop('participant_id', axis=1).sum() +
       df_ESP.drop('participant_id', axis=1).sum()).to_numpy().flatten()
final_scheduled_volume = (df_EBP.drop('participant_id', axis=1).sum() +
                          df_ESP.drop('participant_id', axis=1).sum()).to_numpy().flatten()
mcp = np.array(v_P_df).flatten()

# Ensure lengths match
if not all(len(arr) == T for arr in [purchase_bid, sell_bid, mcv, final_scheduled_volume, mcp]):
    raise ValueError("Mismatch in lengths of input arrays")

# Create final DataFrame
df = pd.DataFrame({
    "Date": dates,
    "Hour": hours,
    "Time_Block": time_blocks,
    "Purchase_Bid": purchase_bid,
    "Sell_Bid": sell_bid,
    "MCV": mcv,
    "Final_Scheduled_Volume": final_scheduled_volume,
    "MCP": mcp
})

output_aggregate_DayAhead = df



def create_buyer_df(dates_list, T, df_EPU, df_EPB, mcp_df):
    """
    Creates a long-format DataFrame for each participant_id based on the
    provided EBP, ESP, and MCP data.

    Parameters:
    dates_list (list): List of dates
    T (int): Time blocks per day
    df_EPU (DataFrame): Cleared Buy Volume data for self-consumption 
    df_EPB (DataFrame): Cleared Buy Volume data for charghing battery 
    mcp_df (DataFrame): Market Clearing Price data

    Returns:
    DataFrame
    """
    final_list = []
    time_blocks = list(range(1, T + 1))
    hours = [(tb - 1) // 4 + 1 for tb in time_blocks]

    # Repeat dates for all time blocks
    all_dates = pd.Series(dates_list.unique()).repeat(T).to_list()

    # Get unique participant IDs
    participant_ids = df_EBP["participant_id"].unique()

    for pid in participant_ids:
        cleared_buy = df_EPB[df_EPB["participant_id"] == pid].drop("participant_id", axis=1).values.flatten() + df_EPU[df_EPU["participant_id"] == pid].drop("participant_id", axis=1).values.flatten()
        scheduled_buy = cleared_buy
        mcp_vals = mcp_df.values.flatten()  # Assuming MCP is same for all participants

        # Build participant-specific DataFrame
        part_df = pd.DataFrame({
            "Date": all_dates,
            "Hour": hours,
            "Time_Block": time_blocks,
            "Participant_ID": pid,
            "Cleared_Buy_Volume": cleared_buy,
            "Scheduled_Buy_Volume": scheduled_buy,
            "MCP": mcp_vals
        })
        final_list.append(part_df)

    # Combine all participants' data
    return pd.concat(final_list, ignore_index=True)


output_buyer_DayAhead_Schedule = create_buyer_df(Date, T, df_EBP, df_ESP, v_P_df)
print(output_buyer_DayAhead_Schedule.head())




def create_seller_df(dates_list, T, df_EBP, df_ESP, mcp_df):
    """
    Creates a long-format DataFrame for each participant_id based on the
    provided EBP, ESP, and MCP data.

    Parameters:
    dates_list (list): List of dates
    T (int): Time blocks per day
    df_ESP (DataFrame): Scheduled Buy Volume from Solar Generation
    df_EBP (DataFrame): Cleared Sell Volume from Battery discharge
    mcp_df (DataFrame): Market Clearing Price data

    Returns:
    DataFrame
    """
    final_list = []
    time_blocks = list(range(1, T + 1))
    hours =[(tb - 1) // 4 + 1 for tb in time_blocks]

    # Repeat dates for all time blocks
    all_dates = pd.Series(dates_list.unique()).repeat(T).to_list()

    # Get unique participant IDs
    participant_ids = df_EBP["participant_id"].unique()

    for pid in participant_ids:
        cleared_sell = df_ESP[df_ESP["participant_id"] == pid].drop("participant_id", axis=1).values.flatten() + df_EBP[df_EBP["participant_id"] == pid].drop("participant_id", axis=1).values.flatten()
        scheduled_sell = cleared_sell
        mcp_vals = mcp_df.values.flatten()  # Assuming MCP is same for all participants

        # Build participant-specific DataFrame
        part_df = pd.DataFrame({
            "Date": all_dates,
            "Hour": hours,
            "Time_Block": time_blocks,
            "Participant_ID": pid,
            "Cleared_Sell_Volume": cleared_sell,
            "Scheduled_Sell_Volume": scheduled_sell,
            "MCP": mcp_vals
        })
        final_list.append(part_df)

    # Combine all participants' data
    return pd.concat(final_list, ignore_index=True)


output_seller_DayAhead_Schedule = create_seller_df(Date, T, df_EBP, df_ESP, v_P_df)
print(output_seller_DayAhead_Schedule.head())



# Collect your DataFrames into two groups
DayAhead_dfs = {
    "output_aggregate_DayAhead": output_aggregate_DayAhead,
    "output_buyer_DayAhead_Schedule": output_buyer_DayAhead_Schedule,
    "output_seller_DayAhead_Schedule": output_seller_DayAhead_Schedule,
}

output_dir = "DayAhead"
output_file_p2p = os.path.join(output_dir, "p2p_"+ comment + ".xlsx")


# Create directory if it doesn't exist
os.makedirs(output_dir, exist_ok=True)

with pd.ExcelWriter(output_file_p2p, engine="openpyxl") as writer:
    # With P2P sheets
    for sheet_name, df in dfs_with_p2p.items():
        df.to_excel(writer, sheet_name=sheet_name[:31], index=False)




model.dispose()
env.dispose()

