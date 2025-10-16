import streamlit as st
import numpy as np
import pandas as pd
import numpy_financial as npf  # <-- FIX 1: Import numpy_financial
import warnings

# Suppress warnings
warnings.filterwarnings("ignore")


# --- CORE FINANCIAL FUNCTIONS (FIXED) ---

def calculate_mortgage_details(loan_amount, initial_rate, term_years, holding_period):
    """
    Calculates monthly payment, remaining balance, and annual interest paid
    for a variable-rate loan.
    """
    principal_remaining = loan_amount
    annual_rates = {}

    # Define variable rates (change every 2 years for the first 6)
    rate_changes = {
        1: initial_rate,
        3: initial_rate - 0.005,
        5: initial_rate - 0.010,
        7: initial_rate - 0.015
    }

    # Determine the rate for each year
    for year in range(1, holding_period + 1):
        if year in rate_changes:
            annual_rates[year] = rate_changes[year]
        elif year > 7:
            annual_rates[year] = rate_changes[7]
        else:
            # Inherit rate from previous year if not a change year
            annual_rates[year] = annual_rates[year - 1] if year > 1 else initial_rate

    monthly_payments = {}
    annual_interest = {}

    for year in range(1, holding_period + 1):
        current_rate = annual_rates[year]
        total_interest_this_year = 0

        # Recalculate monthly payment at the rate change points
        if year in rate_changes:
            rate_months = current_rate / 12
            months_remaining = (term_years * 12) - (12 * (year - 1))

            if principal_remaining > 0 and months_remaining > 0:
                # FIX 2: Use npf.pmt instead of np.pmt
                pmt = npf.pmt(rate_months, months_remaining, -principal_remaining)
            else:
                pmt = 0
            monthly_payment_constant_period = pmt

        monthly_payments[year] = monthly_payment_constant_period

        # Amortize for the year to track interest
        for month in range(1, 13):
            if principal_remaining <= 0:
                break

            interest_paid = principal_remaining * (current_rate / 12)
            principal_paid = monthly_payment_constant_period - interest_paid

            # Final month adjustment
            if principal_paid > principal_remaining:
                principal_paid = principal_remaining

            principal_remaining -= principal_paid
            total_interest_this_year += interest_paid

            if principal_remaining <= 0:
                principal_remaining = 0
                break

        annual_interest[year] = total_interest_this_year

    remaining_balance = principal_remaining

    # Calculate the total annual payments for the holding period
    annual_payments = {y: monthly_payments.get(y, 0) * 12 for y in range(1, holding_period + 1)}

    return annual_payments, remaining_balance, annual_interest


def calculate_npv_rent(holding_period, stock_return, rent_0_annual, rent_increase):
    """Calculates the NPV of the total rent cash flow."""
    npv_rent = 0
    # Annual cash outflows are paid at the end of the year, so discount from year 1
    for t in range(1, holding_period + 1):
        # Rent is R0 in year 1, R0*(1+gR) in year 2, etc. (t-1 exponent)
        rent_t = rent_0_annual * (1 + rent_increase) ** (t - 1)
        npv_rent += rent_t / (1 + stock_return) ** t
    return -npv_rent


def calculate_npv_buy(price, appreciation, holding_period, stock_return, dp_rate, cc_rate, sell_rate, tax_ins_rate,
                      maint_rate, initial_rate, tax_rate, salt_cap):
    """Calculates the NPV of the total buying cash flow, including tax savings."""
    loan_amount = price * (1 - dp_rate)
    down_payment = price * dp_rate

    # --- Cash Flow 0 (Initial Outflows) ---
    closing_costs = loan_amount * cc_rate
    cf_0 = -(down_payment + closing_costs)

    # --- Annual Cash Flows (Outflows and Tax Inflows) ---
    annual_mortgage_payments, remaining_balance, annual_interest = calculate_mortgage_details(
        loan_amount, initial_rate, 30, holding_period
    )

    annual_cash_flows_npv = 0

    for t in range(1, holding_period + 1):
        # Expenses
        house_value_t = price * (1 + appreciation) ** (t - 1)
        total_tax_ins_maint_t = house_value_t * (tax_ins_rate + maint_rate)

        # Estimate of Property Tax component (Assumes 2/3 of TAX_INS_RATE is actual Property Tax)
        property_tax_t = house_value_t * (tax_ins_rate * (2 / 3))

        # Total annual CASH OUTFLOW
        total_outflow_t = annual_mortgage_payments.get(t, 0) + total_tax_ins_maint_t

        # --- Tax Savings (Cash Inflow) ---
        deductible_interest = annual_interest.get(t, 0)

        # Deductible Property Tax is the minimum of actual tax and the SALT cap
        deductible_property_tax = min(property_tax_t, salt_cap)

        # Total Tax Savings (Inflow)
        tax_savings_t = (deductible_interest + deductible_property_tax) * tax_rate

        # Net Annual Cash Flow = Savings - Outflow
        net_cf_t = tax_savings_t - total_outflow_t

        # Discount to PV
        annual_cash_flows_npv += net_cf_t / (1 + stock_return) ** t

    # --- Cash Flow T (Sale Transaction) ---
    sale_price = price * (1 + appreciation) ** holding_period
    selling_costs = sale_price * sell_rate

    # Final Inflow: Sale Price - Selling Costs - Remaining Loan
    cf_T = sale_price - selling_costs - remaining_balance

    # Discount Final Cash Flow to PV
    final_inflow_npv = cf_T / (1 + stock_return) ** holding_period

    # Total NPV Buy (Initial Outflow + Annual Net Flows + Final Flow)
    npv_buy = cf_0 + annual_cash_flows_npv + final_inflow_npv
    return npv_buy


# --- STREAMLIT UI AND EXECUTION ---

st.set_page_config(
    page_title="Rent vs. Buy Financial Model",
    layout="wide"
)

st.title("🏡 Rent vs. Buy Cash Flow Analysis")
st.markdown(
    "Use the sliders and input fields to set the scenario variables and run the full financial model (NPV comparison).")

# --- Sidebar for Fixed Parameters ---
st.sidebar.header("Fixed Parameters")

RENT_MONTHLY = st.sidebar.number_input("Initial Monthly Rent ($)", value=4000, min_value=100)
RENT_INCREASE = st.sidebar.slider("Annual Rent Increase Rate (%)", 0.0, 10.0, 6.0, 0.5) / 100

st.sidebar.subheader("Mortgage & Costs")
INITIAL_MORTGAGE_RATE = st.sidebar.slider("Initial Mortgage Rate (%)", 3.0, 9.0, 6.5, 0.1) / 100
DOWN_PAYMENT_RATE = st.sidebar.slider("Down Payment (%)", 10, 50, 20, 5) / 100
CLOSING_COSTS_LOAN_RATE = st.sidebar.slider("Closing Costs (% of Loan)", 1.0, 5.0, 3.0, 0.5) / 100
SELLING_COSTS_RATE = st.sidebar.slider("Selling Costs (% of Sale Price)", 3.0, 8.0, 5.0, 0.5) / 100

st.sidebar.subheader("Annual Property Expenses")
# Note: Tax_Ins_Rate is defined as (Taxes + Insurance) as a % of home value
TAX_INS_RATE = st.sidebar.slider("Taxes & Insurance (% of Home Value)", 0.5, 3.0, 1.5, 0.1) / 100
MAINTENANCE_RATE = st.sidebar.slider("Maintenance (% of Home Value)", 0.5, 2.0, 1.0, 0.1) / 100

st.sidebar.subheader("Tax Assumptions")
MARGINAL_TAX_RATE = st.sidebar.slider("Marginal Tax Rate (%)", 10, 50, 30, 1) / 100
MAX_PROPERTY_TAX_DEDUCTION = st.sidebar.number_input("Max Property Tax Deduction (SALT Cap $)", value=10000,
                                                     min_value=0)

# --- Main Page for Scenario Variables ---
st.header("Scenario Variables")

col1, col2 = st.columns(2)

with col1:
    st.subheader("House Scenarios")
    HOUSE_PRICES_INPUT = st.multiselect(
        "House Prices ($)",
        options=[800_000, 1_000_000, 1_200_000, 1_500_000, 2_000_000],
        default=[800_000, 1_000_000, 1_200_000, 1_500_000]
    )
    HOUSE_APPRECIATION_INPUT = st.multiselect(
        "Annual Appreciation Rate (%)",
        options=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        default=[1.0, 3.0, 5.0]
    )

with col2:
    st.subheader("Market/Time Scenarios")
    STOCK_RETURNS_INPUT = st.multiselect(
        "Alternative Investment (Stock) Return (%)",
        options=[5.0, 8.0, 10.0, 12.0, 15.0],
        default=[5.0, 8.0, 12.0, 15.0]
    )
    HOLDING_PERIODS_INPUT = st.multiselect(
        "Holding Periods (Years)",
        options=[3, 5, 8, 10, 15, 20],
        default=[3, 5, 8, 10, 15]
    )

# Input Validation
if not (HOUSE_PRICES_INPUT and HOUSE_APPRECIATION_INPUT and STOCK_RETURNS_INPUT and HOLDING_PERIODS_INPUT):
    st.error("Please select at least one option for all scenario variables.")
    st.stop()

# Convert percentages to decimals
HOUSE_APPRECIATION = [r / 100 for r in HOUSE_APPRECIATION_INPUT]
STOCK_RETURNS = [r / 100 for r in STOCK_RETURNS_INPUT]
RENT_0_ANNUAL = RENT_MONTHLY * 12


# --- Run Analysis ---

def run_analysis(prices, app_rates, stock_rates, durations):
    results = []

    # Total scenarios
    total_scenarios = len(prices) * len(app_rates) * len(stock_rates) * len(durations)
    progress_bar = st.progress(0, text=f"Running {total_scenarios} scenarios...")

    count = 0
    for price in prices:
        for app_rate in app_rates:
            for stock_rate in stock_rates:
                for duration in durations:
                    npv_rent = calculate_npv_rent(duration, stock_rate, RENT_0_ANNUAL, RENT_INCREASE)

                    npv_buy = calculate_npv_buy(
                        price, app_rate, duration, stock_rate, DOWN_PAYMENT_RATE,
                        CLOSING_COSTS_LOAN_RATE, SELLING_COSTS_RATE, TAX_INS_RATE,
                        MAINTENANCE_RATE, INITIAL_MORTGAGE_RATE, MARGINAL_TAX_RATE,
                        MAX_PROPERTY_TAX_DEDUCTION
                    )

                    # Difference = NPV_Buy - NPV_Rent (Positive = Buy is better/cheaper)
                    difference = npv_buy - npv_rent

                    results.append({
                        'Price': price,
                        'Appreciation': app_rate,
                        'Stock_Return': stock_rate,
                        'Duration': duration,
                        'NPV_Rent_Cost': -npv_rent,
                        'NPV_Buy_Value': npv_buy,
                        'Difference_Buy_vs_Rent': difference
                    })

                    count += 1
                    progress_bar.progress(count / total_scenarios,
                                          text=f"Running {count}/{total_scenarios} scenarios...")

    progress_bar.empty()
    return pd.DataFrame(results)


if st.button("Run Financial Analysis"):
    df_results = run_analysis(
        HOUSE_PRICES_INPUT, HOUSE_APPRECIATION, STOCK_RETURNS, HOLDING_PERIODS_INPUT
    )

    df_results['Decision'] = np.where(df_results['Difference_Buy_vs_Rent'] > 0, 'BUY', 'RENT')

    # --- Display Detailed Results ---
    st.subheader("Detailed Cash Flow Analysis (NPV to Present Day)")
    df_display = df_results.copy()

    # Format columns for readability
    for col in ['NPV_Rent_Cost', 'NPV_Buy_Value', 'Difference_Buy_vs_Rent']:
        df_display[col] = df_display[col].map('${:,.0f}'.format)

    df_display['Appreciation'] = (df_display['Appreciation'] * 100).map('{:,.1f}%'.format)
    df_display['Stock_Return'] = (df_display['Stock_Return'] * 100).map('{:,.1f}%'.format)

    st.dataframe(df_display, use_container_width=True)

    # --- Display Summary Pivot Table ---
    st.subheader("Summary: Financial Advantage (Buy NPV - Rent NPV)")

    # Pivot the data for easy comparison
    df_pivot = df_results.pivot_table(
        index=['Duration', 'Appreciation'],
        columns=['Stock_Return', 'Price'],
        values='Difference_Buy_vs_Rent'
    )

    # Apply formatting to the pivot table
    df_pivot_display = df_pivot.applymap(lambda x: f"${x:,.0f}")

    # Rename columns/indexes for final output
    df_pivot_display.index.names = ['Duration (Years)', 'Appreciation (%)']

    # FIX APPLIED HERE: Use .columns.values for robust tuple unpacking
    df_pivot_display.columns = [
        f"Gains {sr * 100:.1f}% / P {price:,.0f}"
        for sr, price in df_pivot_display.columns.values
    ]

    st.markdown("Positive values mean **Buying is the cheaper option** (lower NPV cost) in that scenario.")
    st.dataframe(df_pivot_display, use_container_width=True)