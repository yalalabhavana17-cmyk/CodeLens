
from utils import calculate_total


class ShoppingCart:
    def checkout(self, price, quantity):
        return calculate_total(price, quantity)


def main():
    cart = ShoppingCart()
    print(cart.checkout(100, 2))