import json
from time import sleep
 
import requests
 
URL = "www.prism-challenge.com"
PORT = 8082
 
# Please do NOT share this information anywhere, unless you want your team to be cooked.
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
# TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
 
 
def send_get_request(path):
    """
   Sends a HTTP GET request to the server.
   Returns:
       (success?, error or message)
   """
    headers = {"X-API-Code": TEAM_API_CODE}
    response = requests.get(f"http://{URL}:{PORT}/{path}", headers=headers)
 
    # Check whether there was an error sent from the server.
    # 200 is the HTTP Success status code, so we do not expect any
    # other response code.
    if response.status_code != 200:
        return (
            False,
            f"Error - something went wrong when requesting [CODE: {response.status_code}]: {response.text}",
        )
    return True, response.text
 
 
def send_post_request(path, data=None):
    """
   Sends a HTTP POST request to the server.
   Pass in the POST data to data, to send some message.
   Returns:
        (success?, error or message)
   """
    headers = {"X-API-Code": TEAM_API_CODE, "Content-Type": "application/json"}
 
    # Convert the data from python dictionary to JSON string,
    # which is the expected format to be passed
    data = json.dumps(data)
    response = requests.post(f"http://{URL}:{PORT}/{path}", data=data, headers=headers)
 
    # Check whether there was an error sent from the server.
    # 200 is the HTTP Success status code, so we do not expect any
    # other response code.
    if response.status_code != 200:
        return (
            False,
            f"Error - something went wrong when requesting [CODE: {response.status_code}]: {response.text}",
        )
    return True, response.text
 
 
def get_context():
    """
   Query the challenge server to request for a client to design a portfolio for.
   Returns:
       (success?, error or message)
   """
    return send_get_request("/request")
 
 
def get_my_current_information():
    """
   Query your team information.
   Returns:
       (success?, error or message)
   """
    return send_get_request("/info")


def send_portfolio(weighted_stocks):
    """
    Send portfolio stocks to the server for evaluation.
    Returns:
    (success?, error or message)
    """
    # Convert percentage weights to actual quantities based on budget
    success, context = get_context()
    if not success:
        return False, "Failed to get context for budget calculation"

    try:
        context_data = json.loads(context)
        message = context_data.get('message', '')
        budget_str = message.split('$')[1].split()[0].replace(',', '')
        budget = float(budget_str)

        # Calculate quantities
        data = []
        for ticker, weight in weighted_stocks:
            weight_decimal = weight / 100.0
            quantity = int((budget * weight_decimal))
            if quantity > 0:
                data.append({
                    "ticker": ticker,
                    "quantity": quantity
                })

        return send_post_request("/submit", data)

    except Exception as e:
        return False, f"Error building portfolio: {e}"

 
 
success, information = get_my_current_information()
if not success:
    print(f"Error: {information}")
print(f"Team information: ", information)
 
def process_context(context_str):
    """
    Process the context received from the server and extract relevant information.
    Returns:
        dict: Processed context information
    """
    try:
        context_data = json.loads(context_str)
        # Extract information from the message string
        message = context_data.get('message', '')
        
        # Parse the message to extract structured data
        processed_data = {
            'available_stocks': [],  # Will be filled with available stocks from the API
            'age': None,
            'budget': None,
            'salary': None,
            'investment_timeline': None,
            'preferences': {
                'avoid': []
            }
        }
        
        # Extract age
        if 'years old' in message:
            age_str = message.split('years old')[0].split()[-1]
            processed_data['age'] = int(age_str)
            
        # Extract budget
        if '$' in message:
            budget_str = message.split('$')[1].split()[0].replace(',', '')
            processed_data['budget'] = float(budget_str)
            
        # Extract salary
        if 'Salary is $' in message:
            salary_str = message.split('Salary is $')[1].split()[0].replace(',', '')
            processed_data['salary'] = float(salary_str)
            
        # Extract investment timeline
        if 'investment start date was on' in message and 'ended on' in message:
            start_date_str = message.split('start date was on ')[1].split(' and')[0]
            end_date_str = message.split('ended on ')[1].split('.')[0]
            
            from datetime import datetime
            start_date = datetime.strptime(start_date_str, '%B %d, %Y')
            end_date = datetime.strptime(end_date_str, '%B %d, %Y')
            
            # Calculate investment timeline in months
            timeline_months = ((end_date - start_date).days / 30)
            processed_data['investment_timeline'] = timeline_months
            
        # Extract preferences
        if 'avoids' in message:
            avoid_str = message.split('avoids ')[1].split('.')[0]
            processed_data['preferences']['avoid'] = [s.strip() for s in avoid_str.split(' and ')]
            
        return processed_data
    except Exception as e:
        print(f"Error processing context: {str(e)}")
        return None

def analyze_risk_profile(context_data):
    """
    Analyze the client's risk profile from the context data using common risk assessment factors.
    Returns:
        tuple: (risk_profile, risk_score)
        where risk_profile is one of: 'conservative', 'moderate', 'aggressive'
        and risk_score is a value between 0 (lowest risk) and 100 (highest risk)
    """
    # Initialize risk score factors
    risk_score = 0
    
    # 1. Age-based risk assessment (younger can take more risk)
    if 'age' in context_data:
        age = context_data['age']
        if age < 30:
            risk_score += 30  # Young investors can typically handle more risk
        elif age < 50:
            risk_score += 20  # Middle-aged investors moderate risk
        else:
            risk_score += 10  # Older investors typically need more conservative approaches

    # 2. Investment Timeline/Horizon
    timeline = context_data.get('investment_timeline')
    if isinstance(timeline, (int, float)):
        if timeline > 10:
            risk_score += 20
        elif timeline > 5:
            risk_score += 15
        else:
            risk_score += 5
    else:
        # timeline unknown → assign conservative default score
        risk_score += 5


    # 3. Income Stability
    if 'income' in context_data and 'expenses' in context_data:
        income = context_data['income']
        expenses = context_data['expenses']
        savings_ratio = (income - expenses) / income
        if savings_ratio > 0.3:
            risk_score += 15  # High savings ratio allows for more risk
        elif savings_ratio > 0.15:
            risk_score += 10
        else:
            risk_score += 5

    # 4. Investment Experience
    if 'investment_experience' in context_data:
        experience = context_data['investment_experience']
        if experience == 'experienced':
            risk_score += 15
        elif experience == 'intermediate':
            risk_score += 10
        else:
            risk_score += 5

    # 5. Market Conditions (if available)
    if 'market_volatility' in context_data:
        volatility = context_data['market_volatility']
        if volatility == 'low':
            risk_score += 10
        elif volatility == 'medium':
            risk_score += 5
        # High volatility adds no points - be more conservative

    # Determine risk profile based on total score
    if risk_score < 40:
        return ('conservative', risk_score)
    elif risk_score < 70:
        return ('moderate', risk_score)
    else:
        return ('aggressive', risk_score)

def generate_portfolio(context_data, risk_profile):
    """
    Generate a portfolio based on the context and risk profile using modern portfolio theory concepts.
    Returns:
        list: List of tuples containing (ticker, quantity)
    """
    portfolio = []
    risk_level, risk_score = risk_profile

    if 'available_stocks' in context_data:
        stocks = context_data['available_stocks']
        
        # Basic asset allocation based on risk profile
        if risk_level == 'conservative':
            # Conservative: Prefer stable, large-cap stocks, more diversification
            max_single_stock_weight = 15  # Max 15% in any single stock
            min_stocks = max(len(stocks) // 2, 4)  # Use at least half of available stocks
        elif risk_level == 'moderate':
            # Moderate: Balanced approach
            max_single_stock_weight = 20  # Max 20% in any single stock
            min_stocks = max(len(stocks) // 3, 3)  # Use at least a third of available stocks
        else:  # aggressive
            # Aggressive: More concentrated positions allowed
            max_single_stock_weight = 25  # Max 25% in any single stock
            min_stocks = max(len(stocks) // 4, 2)  # Use at least a quarter of available stocks

        # Sort stocks by criteria (if available in context_data)
        selected_stocks = []
        for stock in stocks:
            score = 0
            # Example criteria (adjust based on available data):
            if 'market_cap' in context_data:
                if context_data['market_cap'].get(stock, 'medium') == 'large':
                    score += 3
                elif context_data['market_cap'].get(stock, 'medium') == 'medium':
                    score += 2
            if 'volatility' in context_data:
                if context_data['volatility'].get(stock, 'medium') == 'low':
                    score += 3
                elif context_data['volatility'].get(stock, 'medium') == 'medium':
                    score += 2
            selected_stocks.append((stock, score))

        # Sort stocks by score
        selected_stocks.sort(key=lambda x: x[1], reverse=True)
        
        # Select top N stocks based on risk profile
        num_stocks = max(min_stocks, len(stocks) // 2)
        selected_stocks = selected_stocks[:num_stocks]

        # Calculate weights
        total_score = sum(score for _, score in selected_stocks)
        if total_score == 0:  # If no scoring data available, use equal weights
            weight_per_stock = min(max_single_stock_weight, 100 // len(selected_stocks))
            portfolio = [(stock, weight_per_stock) for stock, _ in selected_stocks]
        else:
            # Weight by score, but cap at max_single_stock_weight
            portfolio = []
            remaining_weight = 100
            for stock, score in selected_stocks:
                weight = min(max_single_stock_weight, 
                           int((score / total_score) * 100))
                if remaining_weight - weight < 0:
                    weight = remaining_weight
                portfolio.append((stock, weight))
                remaining_weight -= weight

                if remaining_weight <= 0:
                    break

            # Distribute any remaining weight
            if remaining_weight > 0 and portfolio:
                additional_per_stock = remaining_weight // len(portfolio)
                for i in range(len(portfolio)):
                    stock, weight = portfolio[i]
                    portfolio[i] = (stock, weight + additional_per_stock)

    return portfolio

# Main execution flow
success, context = get_context()
if not success:
    print(f"Error: {context}")
    exit(1)

print(f"Context provided: ", context)

# Process the context
context_data = process_context(context)
if context_data is None:
    print("Failed to process context")
    exit(1)

# Analyze risk profile
risk_profile = analyze_risk_profile(context_data)
print(f"Determined risk profile: {risk_profile}")

# Generate portfolio
portfolio = generate_portfolio(context_data, risk_profile)
if portfolio:
    print("Generated portfolio:")
    for stock, weight in portfolio:
        print(f"  {stock}: {weight}%")
    
    # Send the portfolio to the server
    success, result = send_portfolio(portfolio)
    if not success:
        print(f"Error submitting portfolio: {result}")
    else:
        print(f"Portfolio submitted successfully: {result}")
else:
    print("Failed to generate portfolio")
portfolio = [("AAPL", 10000), ("MSFT", 1)]
 
success, response = send_portfolio(portfolio)
if not success:
    print(f"Error: {response}")
print(f"Evaluation response: ", response)
