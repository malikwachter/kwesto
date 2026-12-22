"""Tests make hundreds of accounts. With the real password hash cost (accounts.SCRYPT) the suite takes
three times as long, so test files import this first. TestHashCost in test_accounts checks the real cost."""
import accounts

REAL_SCRYPT = accounts.SCRYPT
accounts.SCRYPT = {"n": 2**10, "r": 8, "p": 1}
