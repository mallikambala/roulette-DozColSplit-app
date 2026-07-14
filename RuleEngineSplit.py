import os
from flask import Flask, request, render_template, redirect, url_for, session

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "split_strategy_secure_key!")

class SplitStrategyCalculator:
    def __init__(self, total_pl=0, mode="Normal", last_dozen=None, last_column=None,
                 win_streak=0, loss_streak=0, partial_streak=0, warning=None, highest_total=0, lowest_total=0,
                 dozen_bet_amount=1250, col_bet_amount=1250):
        self.total_pl = total_pl
        self.mode = mode
        self.last_dozen = last_dozen
        self.last_column = last_column
        self.win_streak = win_streak
        self.loss_streak = loss_streak
        self.partial_streak = partial_streak # NEW: Track consecutive partial losses
        self.warning = warning
        self.highest_total = highest_total
        self.lowest_total = lowest_total
        self.dozen_bet_amount = dozen_bet_amount
        self.col_bet_amount = col_bet_amount

    def get_dozen(self, number):
        if number == 0: return 0
        elif 1 <= number <= 12: return 1
        elif 13 <= number <= 24: return 2
        elif 25 <= number <= 36: return 3
        return 0

    def get_column(self, number):
        if number == 0: return 0
        elif number % 3 == 1: return 1
        elif number % 3 == 2: return 2
        elif number % 3 == 0: return 3
        return 0

    def get_bet(self, last_indicator):
        if last_indicator == 0 or last_indicator is None:
            return None
        if self.mode == "Normal":
            return [1, 2] if last_indicator == 1 else [2, 3] if last_indicator == 2 else [3, 1]
        else:
            return [1, 3] if last_indicator == 1 else [2, 1] if last_indicator == 2 else [3, 2]

    def process_number(self, number):
        dozen = self.get_dozen(number)
        column = self.get_column(number)

        # 1. First Spin Setup
        if self.last_dozen is None or self.last_column is None:
            self.last_dozen = 1 if dozen == 0 else dozen
            self.last_column = 1 if column == 0 else column
            self.highest_total = self.total_pl
            self.lowest_total = self.total_pl
            return self._build_result(number, dozen, column, None, 0, "First spin setup.", None, "neutral", 0)

        # 2. Generate Bets
        dozen_bet = self.get_bet(self.last_dozen)
        col_bet = self.get_bet(self.last_column)
        active_bet = {"dozens": dozen_bet, "columns": col_bet}
        current_mode = self.mode

        # 3. Dynamic Math Calculation
        total_bet_placed = 0
        returns = 0
        win_dozen = False
        win_col = False

        if dozen_bet:
            total_bet_placed += self.dozen_bet_amount * 2
            win_dozen = (dozen != 0 and dozen in dozen_bet)
            if win_dozen: returns += self.dozen_bet_amount * 3

        if col_bet:
            total_bet_placed += self.col_bet_amount * 2
            win_col = (column != 0 and column in col_bet)
            if win_col: returns += self.col_bet_amount * 3

        pl = returns - total_bet_placed

        # 4. Result Classification, Streaks & Warnings
        if pl > 0:
            result_type = "win"
            reason = f"Double Win! Dozen {dozen} & Col {column} hit."
            self.mode = "Normal"
            self.win_streak += 1
            self.loss_streak = 0
            self.partial_streak = 0

            # Win Warning
            if self.win_streak >= 5:
                self.warning = f"⚠️ Win streak of {self.win_streak}! Consider stopping while ahead."
            else:
                self.warning = None

        elif pl < 0 and pl > -total_bet_placed:
            result_type = "partial"
            reason = f"Partial Loss. Only {'Dozen' if win_dozen else 'Col'} hit."
            self.mode = "Recovery" if self.mode == "Normal" else "Normal"
            self.win_streak = 0
            self.loss_streak = 0
            self.partial_streak += 1

            # Partial Loss Warning
            if self.partial_streak >= 5:
                self.warning = f"⚠️ Partial loss streak of {self.partial_streak}! Slowly bleeding bankroll."
            else:
                self.warning = None

        else:
            result_type = "loss"
            reason = f"Total Loss. Missed both Dozens and Columns."
            self.mode = "Recovery" if self.mode == "Normal" else "Normal"
            self.win_streak = 0
            self.partial_streak = 0
            self.loss_streak += 1

            # Total Loss Warning
            if self.loss_streak >= 2:
                self.warning = f"⚠️ TOTAL LOSS STREAK of {self.loss_streak}! High risk."
            else:
                self.warning = None

        # Update Pointers
        self.last_dozen = 1 if dozen == 0 else dozen
        self.last_column = 1 if column == 0 else column

        self.highest_total = max(self.highest_total, self.total_pl + pl)
        self.lowest_total = min(self.lowest_total, self.total_pl + pl)
        self.total_pl += pl

        return self._build_result(number, dozen, column, active_bet, pl, reason, current_mode, result_type, total_bet_placed)

    def _build_result(self, number, dozen, col, bet, pl, reason, current_mode, result_type, cost):
        return {
            "number": number, "dozen": dozen, "column": col, "bet": bet,
            "pl": pl, "total": self.total_pl, "mode": current_mode,
            "next_bet": {"dozens": self.get_bet(self.last_dozen), "columns": self.get_bet(self.last_column)},
            "next_mode": self.mode, "reason": reason, "result_type": result_type, "cost": cost,
            "warning": self.warning,
            "highest_total": self.highest_total, "lowest_total": self.lowest_total
        }

def generate_board():
    red_nums = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
    nums = []
    for i in range(1, 37):
        color = "red" if i in red_nums else "black"
        nums.append({"num": i, "color": color})
    return nums

board_data = generate_board()

@app.route("/", methods=["GET", "POST"])
def index():
    if "dozen_amt" not in session: session["dozen_amt"] = 1250
    if "col_amt" not in session: session["col_amt"] = 1250

    if "calc" not in session:
        session["calc"] = SplitStrategyCalculator(
            dozen_bet_amount=session["dozen_amt"],
            col_bet_amount=session["col_amt"]
        ).__dict__
        session["history"] = []

    calc = SplitStrategyCalculator(**session["calc"])
    if request.method == "POST" and "number" in request.form:
        result = calc.process_number(int(request.form["number"]))
        session["history"].append(result)
        session["calc"] = calc.__dict__

    return render_template("index.html",
                           calc_history=session["history"],
                           board=board_data,
                           dozen_amt=session["dozen_amt"],
                           col_amt=session["col_amt"])

@app.route("/update_settings", methods=["POST"])
def update_settings():
    d_amt = int(request.form.get("dozen_amt", 1250))
    c_amt = int(request.form.get("col_amt", 1250))

    session["dozen_amt"] = d_amt
    session["col_amt"] = c_amt

    if session.get("history"):
        calc = SplitStrategyCalculator(dozen_bet_amount=d_amt, col_bet_amount=c_amt)
        new_history = []
        for entry in session["history"]:
            new_history.append(calc.process_number(entry["number"]))
        session["calc"] = calc.__dict__
        session["history"] = new_history
    elif session.get("calc"):
        session["calc"]["dozen_bet_amount"] = d_amt
        session["calc"]["col_bet_amount"] = c_amt

    return redirect(url_for("index"))

@app.route("/reset", methods=["POST"])
def reset():
    d_amt = session.get("dozen_amt", 1250)
    c_amt = session.get("col_amt", 1250)
    session.clear()
    session["dozen_amt"] = d_amt
    session["col_amt"] = c_amt
    return redirect(url_for("index"))

@app.route("/undo", methods=["POST"])
def undo():
    if session.get("history"):
        session["history"].pop()
        calc = SplitStrategyCalculator(dozen_bet_amount=session["dozen_amt"], col_bet_amount=session["col_amt"])
        for entry in session["history"]: calc.process_number(entry["number"])
        session["calc"] = calc.__dict__
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True, port=5001)
