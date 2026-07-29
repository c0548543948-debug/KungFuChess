def main():
    from client.ui.sound_player import SoundPlayer
    from client.bus.event_bus import client_bus
    from client.bus.events import ClientEvent
    from client.bus import subscribers
    import time

    player = SoundPlayer()
    subscribers.register_all(client_bus, player)
    print(f"צלילים שנטענו: {player.loaded_names()}\n")
    for event in ClientEvent:
        print(f"  מפרסם {event.name}")
        client_bus.publish(event, {})
        time.sleep(1.2)
    print("\nהשתקה:")
    player.toggle_mute()
    client_bus.publish(ClientEvent.PIECE_CAPTURED, {})
    print("  פורסם במצב מושתק — לא אמור להישמע כלום")


if __name__ == "__main__":
    main()