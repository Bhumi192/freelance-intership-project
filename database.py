from pymongo import MongoClient

client = MongoClient("mongodb://localhost:27017/")

db = client["freelance_platform"]

users = db["users"]
tasks = db["tasks"]
bids = db["bids"]
ratings = db["ratings"]
messages = db["messages"]